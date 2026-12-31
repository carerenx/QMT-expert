"""Dedicated minute runner using shared durable order/account infrastructure."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from Stragety.RedisQMT.A144.core.csi500_membership import ensure
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize, load_universe, TIMES
from Stragety.RedisQMT.A144.core.dual_regime_execution import (
    Journal, RedisBroker, exclusive_state, new_state, fee,
)
from Stragety.RedisQMT.A144.core.suspensions import suspension_valuations, is_suspended


def log(message):
    print(f'[{datetime.now():%H:%M:%S}] {message}', flush=True)


def request(data, codes, period, end, count=300, start='', adjustment='none'):
    return data.get_market_data_ex(['open', 'high', 'low', 'close', 'volume', 'amount'],
        sorted(codes), period=period, start_time=start, end_time=end, count=count,
        dividend_type=adjustment, fill_data=False, chunk_size=40, timeout_seconds=30, use_formula=False)


def prepare(data, policy, universe, today):
    ensure(universe, data, today, lookback=3, auto_refresh=True)
    calendar = data.get_trading_dates('SH', end_time=today, count=300)
    dates = sorted({str(value) if len(str(value)) == 8 and str(value).isdigit()
        else pd.Timestamp(value, unit='ms', tz='UTC').tz_convert('Asia/Shanghai').strftime('%Y%m%d')
        for value in calendar})
    if today not in dates:
        raise ValueError('Not a confirmed trading session')
    prior = [date for date in dates if date < today]
    if len(prior) < 250:
        raise ValueError('Need 250 completed trading sessions')
    memberships, current = load_universe(universe, prior, today, lookback=3)
    codes = set.union(*memberships.values()) | current
    raw = request(data, codes | {'000905.SH'}, '1d', prior[-1])
    adjusted = request(data, codes, '1d', prior[-1], adjustment='front')
    benchmark = normalize(raw['000905.SH'], prior[-1])
    histories = {}
    for code in codes:
        frame = normalize(adjusted.get(code), prior[-1])
        frame = suspension_valuations(frame, code, prior)
        unadjusted = suspension_valuations(normalize(raw.get(code), prior[-1]), code, prior)
        if frame.index[-1] != prior[-1] or unadjusted.index[-1] != prior[-1]:
            raise ValueError('Stale daily history: ' + code)
        result = policy.indicators(frame)
        result['benchmark_ret10'] = benchmark.close.pct_change(10, fill_method=None)
        result['below20_twice'] = result.close.lt(result.ma20) & result.close.shift().lt(result.ma20.shift())
        result['raw_close'] = unadjusted.close
        histories[code] = result
    breadth = {}
    for date, members in memberships.items():
        values = []
        for code in members:
            history = histories[code]
            if date not in history.index or pd.isna(history.loc[date, 'ma20']):
                raise ValueError('Incomplete MA20 breadth: ' + code + ':' + date)
            values.append(history.loc[date, 'close'] > history.loc[date, 'ma20'])
        breadth[date] = sum(values) / 500.
    gates = policy.market_gate(benchmark, pd.Series(breadth))
    enabled = bool(gates.get(prior[-1], False))
    for history in histories.values():
        history['market_enabled'] = gates.reindex(history.index).fillna(False).astype(bool)
    candidates = {}
    for code in sorted(current):
        row = histories[code].iloc[-1]
        if (not enabled or len(histories[code]) < 250 or row.amount20 < 1e8
                or row.suspended or is_suspended(code, today)):
            continue
        reversal = bool(row.reversal and row.ret10 > row.benchmark_ret10)
        if not row.rebound and not reversal:
            continue
        detail = data.get_instrument_detail(code) or {}
        name = str(detail.get('InstrumentName') or '')
        listing = str(detail.get('OpenDate') or '').split('.')[0]
        if not name or 'ST' in name.upper() or '退' in name or not (len(listing) == 8 and listing.isdigit()):
            continue
        if sum(listing <= date < today for date in dates) < 250:
            continue
        candidates[code] = 'trend' if reversal else 'rebound'
    log(f'[Daily] completed={prior[-1]} breadth20={breadth[prior[-1]]:.1%} enabled={enabled} candidates={candidates}')
    return histories, candidates, dates


def synchronize(journal):
    state = journal.state
    for code, position in state['positions'].items():
        if 'mode' not in position:
            setup = state['setups'][code]
            position.update(setup)
            position['entry'] = position['buy_notional'] / position['bought']
            position['initial_r'] = position['entry'] - position['stop']
    cursor = state.get('trade_cursor', 0)
    for trade in state['trades'][cursor:]:
        state['cooldowns'][trade['code']] = dict(date=trade['exit_date'],
            sessions=3 if trade['exit_reason'] == 'stop' else 0)
    state['trade_cursor'] = len(state['trades'])


def intents(policy, journal, histories, candidates, dates, bars, actual, cash, stamp, signal):
    state = journal.state
    today = stamp[:8]
    available = min(cash, state['cash'])
    equity = state['cash'] + sum(p['quantity'] * float(bars[c].close.iloc[-1])
        for c, p in state['positions'].items())
    # Do not replace outstanding orders or spend their reservations.
    if journal.active():
        return []
    result = []
    for code, position in state['positions'].items():
        history = histories[code].copy()
        factor = float(history.raw_close.iloc[-1] / history.close.iloc[-1])
        offset = float(history.raw_close.iloc[-1] - history.close.iloc[-1])
        # QMT can use additive front adjustment: the price ratio then varies
        # even with a constant adjustment. Neither form changing is tolerated.
        same_ratio = math.isclose(factor, position['factor'], rel_tol=1e-6)
        same_offset = 'offset' in position and math.isclose(offset, position['offset'], abs_tol=1e-6)
        if not (same_ratio or same_offset):
            raise RuntimeError('Corporate-action adjustment changed; explicit position migration required: ' + code)
        for column in ('open', 'high', 'low', 'close', 'ma20', 'atr'):
            history[column] *= factor
        policy.update_position(position, history)
        row = bars[code].iloc[-1]
        if row.close <= position['stop']:
            position['exit_reason'] = 'stop'
        elif position['mode'] == 'rebound' and row.close >= position['entry'] + 2 * position['initial_r']:
            position['exit_reason'] = '2R'
        if position['exit_reason']:
            quantity = min(position['quantity'], actual.get(code, {}).get('sellable', 0))
            if quantity:
                result.append(dict(code=code, side='SELL', quantity=quantity,
                    limit=math.floor(float(row.close) * .999 * 100) / 100))
    if result or not ('094500' <= signal[8:] <= '143000'):
        return result
    choices = sorted(candidates, key=lambda code: (-float(histories[code].ret10.iloc[-1]), code))
    # Existing trend positions may add once after a completed-day MA20 retest.
    choices += [code for code, p in state['positions'].items()
                if p['mode'] == 'trend' and p['retest'] and not p['added'] and state['initial_cash'] > 3000
                and bool(histories[code]['market_enabled'].iloc[-1])]
    for code in dict.fromkeys(choices):
        position = state['positions'].get(code)
        if is_suspended(code, today) or state.get('entry_days', {}).get(code) == today:
            continue
        if position and (state['initial_cash'] <= 3000 or position['mode'] != 'trend'
                         or position['exit_reason'] or not position['retest'] or position['added']):
            continue
        if not position and (len(state['positions']) >= policy.MAX_POSITIONS or code in actual):
            continue
        cooldown = state['cooldowns'].get(code)
        if cooldown and sum(cooldown['date'] < date <= today for date in dates) <= cooldown['sessions']:
            continue
        frame = bars[code]
        if not policy.minute_trigger(frame):
            continue
        row = histories[code].iloc[-1]
        factor = float(row.raw_close / row.close)
        price = math.ceil(float(frame.close.iloc[-1]) * 1.001 * 100) / 100
        if price > row.raw_close + .8 * row.atr * factor:
            continue
        stop = position['stop'] if position else float((row.structure_low - .2 * row.atr) * factor)
        held = 0 if position is None else position['quantity']
        budget = max(0., equity - held * price) if position else equity * policy.INITIAL_WEIGHT
        quantity = policy.size_order(equity, available, price, stop, budget, held)
        # Star-market minimum initial buy is 200 shares; never round risk up.
        if code.startswith(('688', '689')) and quantity < 200:
            continue
        if quantity <= 0:
            continue
        if position is None:
            state['setups'][code] = dict(mode=candidates[code], stop=stop, peak=price,
                age=0, retest=False, added=False, factor=factor, offset=float(row.raw_close-row.close),
                processed=str(histories[code].index[-1]))
        else:
            position['added'] = True
        state.setdefault('entry_days', {})[code] = today
        result.append(dict(code=code, side='BUY', quantity=quantity, limit=price))
        break
    return result


def run(policy, argv=None):
    parser = argparse.ArgumentParser(description=policy.__doc__)
    parser.add_argument('--mode', choices=('check', 'signal', 'live'), default='check')
    parser.add_argument('--capital', type=float, default=2500.)
    parser.add_argument('--state', type=Path)
    args = parser.parse_args(argv)
    if not math.isfinite(args.capital) or args.capital <= 0:
        parser.error('capital must be finite and positive')
    from Stragety.RedisQMT.ReboundReversal.config import ACCOUNT
    from bigqmt_signal_trader.xtquant_compat import configure, load_client_config, StockAccount
    if load_client_config().get('account_id') != ACCOUNT:
        raise RuntimeError('Client/strategy account mismatch')
    trader, data = configure(account_id=ACCOUNT, timeout_seconds=30)
    ping = trader.client.call('ping')
    if not ping.get('pong') or ping.get('account_id') != ACCOUNT:
        raise RuntimeError('Bridge account not confirmed')
    broker = RedisBroker(trader, StockAccount(ACCOUNT), policy.STRATEGY)
    root = Path(policy.__file__).parent
    path = args.state or root / 'state' / f'{policy.STRATEGY}_{ACCOUNT}.json'
    fingerprint = hashlib.sha256(Path(policy.__file__).read_bytes() + Path(__file__).read_bytes()).hexdigest()
    with exclusive_state(path):
        state = json.loads(path.read_text(encoding='utf-8')) if path.exists() else new_state(ACCOUNT, args.capital, policy.STRATEGY)
        if state['account'] != ACCOUNT or state['strategy'] != policy.STRATEGY or state.get('implementation', fingerprint) != fingerprint:
            raise RuntimeError('Checkpoint identity/implementation mismatch; explicit migration required')
        state['implementation'] = fingerprint
        state.setdefault('setups', {})
        journal = Journal(path, state)
        cash, actual = broker.snapshot()
        if not path.exists() and args.capital > cash:
            if args.mode == 'live':
                raise RuntimeError('capital exceeds broker available cash')
            log('[Check] capital exceeds available cash; LIVE blocked')
        histories = {}
        prepared = ''
        last_logged = ''
        while True:
            now = datetime.now(ZoneInfo('Asia/Shanghai'))
            today = now.strftime('%Y%m%d')
            stamp = now.strftime('%Y%m%d%H%M00')
            unresolved = journal.reconcile(broker, today)
            synchronize(journal)
            cash, actual = broker.snapshot()
            journal.check_positions(actual)
            if prepared != today:
                universe = root.parent / 'A144/state/csi500_membership.json'
                histories, candidates, dates = prepare(data, policy, universe, today)
                if set(state['positions']) - set(histories):
                    raise RuntimeError('Owned code outside dated universe; explicit history preparation required')
                prepared = today
            if args.mode == 'check':
                log(f'[Check] available={cash:.2f} owned={len(state["positions"])} no orders submitted')
                return 0
            if args.mode == 'live':
                journal.save()
                if unresolved:
                    log('[Recovery] unresolved broker order identity; no resend')
                    time.sleep(5)
                    continue
                journal.cancel_stale(broker, stamp)
            session = '093200' <= stamp[8:] <= '113000' or '130100' <= stamp[8:] <= '145700'
            completed = [today + value for value in TIMES if today + value < stamp]
            if not session or not completed or completed[-1] <= state['last_signal']:
                time.sleep(5)
                continue
            signal = completed[-1]
            codes = set(candidates) | set(state['positions'])
            bars = request(data, codes, '1m', signal, -1, today + '093100') if codes else {}
            required = [today + value for value in TIMES if today + value <= signal]
            for code in codes:
                bars[code] = normalize(bars.get(code), signal, daily=False)
                if list(bars[code].index) != required:
                    raise ValueError('Incomplete current minute history: ' + code)
            if datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d%H%M00') != stamp:
                log('[Timing] data request crossed execution minute; expired signal skipped')
                continue
            orders = intents(policy, journal, histories, candidates, dates, bars, actual, cash, stamp, signal)
            for order in orders:
                order.update(key=f'{policy.STRATEGY}-{signal}-{order["code"]}-{order["side"]}',
                    signal=signal, execution_stamp=stamp, date=today, sleeve='primary')
                log('[Intent] ' + str(order))
                if args.mode == 'live':
                    journal.submit(broker, order, stamp)
            if signal != last_logged:
                log(f'[{args.mode}] signal={signal} intents={len(orders)}')
                last_logged = signal
            state['last_signal'] = signal
            if args.mode == 'live':
                journal.save()
            time.sleep(5)
