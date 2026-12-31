"""Single-session BigQMT Pipe execution for DayT_v0652_FiberCycle.md."""
import argparse
from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import time

from .execution_journal import ExecutionJournal
from .fiber_state import state_view
from .logger import FileLogger, _log, set_logger

CODE = '601869.SH'
CST = timezone(timedelta(hours=8))
TERMINAL = {53, 54, 56, 57}  # part-cancelled, cancelled, filled, rejected


def now():
    return datetime.now(CST)


def stamp(value):
    key = str(value).replace('-', '').replace(':', '').replace(' ', '')
    if len(key) == 13 and key.isdigit():
        return datetime.fromtimestamp(int(key) / 1000, CST).strftime('%Y%m%d%H%M%S')
    return key


def bars(data, period, start, end):
    frame = data.get_market_data_ex(
        ['close', 'volume'], [CODE], period=period, start_time=start, end_time=end,
        dividend_type='none', fill_data=False)[CODE]
    result = {}
    for key, row in frame.iterrows():
        label = stamp(key)
        if period == '1d':
            label = label[:8]
        if label in result:
            raise ValueError('duplicate bar ' + label)
        result[label] = row
    return result


def replay(data, cycle, today):
    dates = [stamp(d)[:8] for d in data.get_trading_dates('SH', cycle.day, today)]
    if (today <= cycle.day or dates != sorted(set(dates)) or not dates
            or dates[0] != cycle.day or dates[-1] != today):
        raise ValueError('calendar incomplete or not a trading day')
    daily = bars(data, '1d', cycle.day, dates[-2])
    if sorted(daily) != dates[:-1] or abs(float(daily[cycle.day].close) - cycle.previous) > .005:
        raise ValueError('daily coverage or checkpoint mismatch')
    # Include a known payment to distinguish an empty response from no new dividends.
    actions = data.get_divid_factors(CODE, '20261110', today)
    payments = {}
    for key, row in actions.iterrows():
        day = stamp(key)[:8]
        if day in payments or any(row[k] != 0 for k in ('stockGift', 'stockBonus', 'allotNum', 'gugai')):
            raise ValueError('unsupported corporate action ' + day)
        payments[day] = float(row.interest)
    if payments.get('20261110') != 1.06 or any(
            d > cycle.day and d not in dates for d in payments):
        raise ValueError('dividend coverage mismatch')
    for day in dates[:-1]:
        row = daily[day]
        if not math.isfinite(row.volume) or row.volume <= 0 or not math.isfinite(row.close):
            raise ValueError('invalid daily bar ' + day)
        if day != cycle.day:
            cycle.close_session(day, float(row.close), payments.get(day, 0.))
    dividend = payments.get(today, 0.)
    if not 0 <= dividend < cycle.previous:
        raise ValueError('invalid current dividend')
    _log(f'{cycle.day} index={cycle.closes[-1]:.4f} peak={cycle.peak:.4f} invested={cycle.invested}')
    view = state_view(cycle)
    _log('STATE armed={armed} exit_line={exit_line} arm_level={arm_level} note={note}'.format(
        armed=view.get('armed'),
        exit_line=view.get('exit_line'),
        arm_level=view.get('arm_level'),
        note=view.get('note')))
    return cycle.previous - dividend


def inventory(trader, account):
    asset = trader.query_stock_asset(account)
    positions = trader.query_stock_positions(account)
    if asset is None or asset.account_id != account.account_id or positions is None:
        raise ValueError('invalid account snapshot')
    if any(p.account_id != account.account_id for p in positions):
        raise ValueError('position account mismatch')
    holding = [p for p in positions if p.stock_code == CODE]
    if not holding:
        return 0, 0, float(asset.cash)
    position, = holding
    if int(position.volume) != position.volume or int(position.can_use_volume) != position.can_use_volume:
        raise ValueError('invalid position')
    return int(position.volume), int(position.can_use_volume), float(asset.cash)


def check_tick(tick, reference, clock):
    age = clock.timestamp() - float(tick['time']) / 1000
    price = float(tick['lastPrice'])
    if (not -2 <= age <= 10 or not abs(float(tick['lastClose']) - reference) <= .011
            or not abs(price / reference - 1) < .095):
        raise ValueError('stale tick, reference mismatch or price guard')


def monitor(trader, account, journal, state):
    """Resume by exact client remark even if submit timed out before returning an ID."""
    if state['done']:
        return
    cutoff = state['day'] + '093600'
    deadline = max(now() + timedelta(seconds=15),
                   datetime.strptime(cutoff, '%Y%m%d%H%M%S').replace(tzinfo=CST) + timedelta(minutes=1))
    cancelled = False
    last = None
    while True:
        try:
            matches = [o for o in trader.query_stock_orders(account)
                       if o.stock_code == CODE and o.account_id == account.account_id
                       and (o.order_remark == state['remark'] or
                            (not o.order_remark and state.get('id') == str(o.order_id)))]
        except Exception as exc:
            _log(f'Order query failed: {exc}')
            matches = []
        if matches:
            order, = matches
            status = order.order_status
            filled = order.traded_volume
            if (order.order_type != state['side'] or order.order_volume != state['size']
                    or abs(order.price - state['price']) > .001
                    or not 0 <= filled <= state['size'] or (status == 56 and filled != state['size'])
                    or (state.get('id') and state['id'] != str(order.order_id))):
                raise RuntimeError('order mismatch, check broker immediately')
            if last != (status, filled):
                _log(f'{state["remark"]} status={status} filled={filled}/{state["size"]}')
                last = (status, filled)
            if status in TERMINAL:
                journal.write(dict(state, done=True, status=status, filled=filled))
                return
            if (not cancelled and now().strftime('%Y%m%d%H%M%S') >= cutoff
                    and status in (48, 49, 50, 55) and order.order_id and order.order_id != -1):
                try:
                    cancelled = trader.cancel_order_stock(account, order.order_id) == 0
                    _log(f'Cancel request accepted={cancelled}, awaiting final report')
                except Exception as exc:
                    _log(f'Cancel uncertain: {exc}')
                    cancelled = True
        if now() >= deadline:
            raise RuntimeError('unresolved order, check and cancel at broker immediately')
        time.sleep(1)


def session(conn, account, cycle, journal=None):
    trader = conn.trader
    data = conn.xtdata
    today = now().strftime('%Y%m%d')
    if journal is not None:
        state = journal.read()
        if state and state['day'] == today:
            _log('Already attempted today. Checking prior order only.')
            return monitor(trader, account, journal, state)
        if state and (not state['done'] or state['day'] > today):
            raise RuntimeError('unresolved journal, reconcile with broker first')
    reference = replay(data, cycle, today)
    start = today + '093500'
    end = today + '093600'
    while now().strftime('%Y%m%d%H%M%S') < start:
        time.sleep(1)
    if now().strftime('%Y%m%d%H%M%S') >= end:
        _log('Outside 09:35 window. No order.')
        return
    while True:
        minute = bars(data, '1m', today + '093100', start).get(start)
        if minute is not None and minute.volume > 0:
            break
        if now().strftime('%Y%m%d%H%M%S') >= end:
            raise RuntimeError('missing 09:35 bar')
        time.sleep(1)
    if not math.isfinite(minute.volume):
        raise ValueError('invalid minute volume')
    orders = trader.query_stock_orders(account)
    if orders is None or any(o.stock_code == CODE for o in orders):
        raise RuntimeError('orders unavailable or symbol already traded/entrusted today')
    holdings = inventory(trader, account)
    size, price = cycle.plan(today, 935, float(minute.close), *holdings)
    capacity = int(minute.volume // 100) * 100  # Pipe volume in lots
    size = max(-capacity, min(capacity, size))
    _log(f'{CODE} shares/available/cash={holdings} close={minute.close} size={size} limit={price}')
    if not size:
        return
    tick = data.get_full_tick([CODE])[CODE]
    check_tick(tick, reference, now())
    if not abs(price / reference - 1) < .095 or not start <= now().strftime('%Y%m%d%H%M%S') < end:
        raise ValueError('limit or time outside guard')
    if journal is None:
        _log('SIGNAL only')
        return

    from xtquant import xtconstant
    side = xtconstant.STOCK_BUY if size > 0 else xtconstant.STOCK_SELL
    state = dict(day=today, remark='FC652' + today, side=side, size=abs(size), price=price, done=False)
    journal.write(state)
    clock = now()
    if not start <= clock.strftime('%Y%m%d%H%M%S') < end:
        journal.write(dict(state, done=True, status='expired'))
        return
    try:
        check_tick(tick, reference, clock)
    except ValueError:
        journal.write(dict(state, done=True, status='stale'))
        raise
    try:
        order_id = trader.order_stock(account, CODE, side, abs(size), xtconstant.FIX_PRICE,
                                      price, 'Fiber652', state['remark'])
        if order_id and order_id != -1:
            state['id'] = str(order_id)
            journal.write(state)
    except Exception as exc:
        _log(f'Unknown submit outcome, will not retry: {exc}')
    monitor(trader, account, journal, state)


def main(factory):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('--mode', default='signal', choices=['signal', 'live'])
    args = parser.parse_args()
    from core.config import ACCOUNT
    from .connector import MiniQMTConnector

    journal = None
    if args.mode == 'live':
        _log(f'LIVE {ACCOUNT} {CODE} 可从零建仓，使用全部可用现金或卖出全部可卖整手。请停用冲突策略。')
        if input('Type yes to continue: ').strip().lower() != 'yes':
            return
        journal = ExecutionJournal(Path(__file__).resolve().parents[4] / 'output/v0652/live.json', ACCOUNT)
    logger = FileLogger(CODE, version='v0652')
    set_logger(logger)
    conn = MiniQMTConnector()
    try:
        if journal is not None:
            journal.acquire()
        if not conn.connect_data() or not conn.connect_trade() or conn._account_obj.account_id != ACCOUNT:
            raise RuntimeError('connection failed or account mismatch')
        _log(f'v0652 {args.mode} {CODE}')
        session(conn, conn._account_obj, factory(), journal)
    finally:
        conn.disconnect()
        if journal is not None:
            journal.close()
        logger.close()
        set_logger(None)
