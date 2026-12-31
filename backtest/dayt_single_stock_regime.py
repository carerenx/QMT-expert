"""Offline fixed-period QMT minute replay for single-stock DayT."""

import argparse
from datetime import timedelta
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from backtest.replay_v0628_qmt import Broker, Clock, SharedExchange
from Stragety.MiniQMT_Stragety.DayT import DayT_v0632_SingleStockRegimeDayT as strategy
from Stragety.MiniQMT_Stragety.core.dayt_net_risk import FeeEstimate


DATA = Path('analysis/dayt_v0628_qmt_1m_20261125')
CAPITAL = 17127.58
SYMBOL = strategy.SYMBOL


def load_broker(source, symbol=SYMBOL):
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
    names = ('daily_coverage.json', 'daily_front.pkl', 'candidate_daily_raw.pkl',
             'candidate_factors.pkl', symbol + '_1m_full.csv')
    if symbol != SYMBOL:
        names += ('calendar.json',)
    hashes = {}
    for name in names:
        expected, = (v for k, v in manifest['sha256'].items() if Path(k).name == name)
        actual = hashlib.sha256((source / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError('QMT snapshot hash mismatch: ' + name)
        hashes[name] = actual
    calendar = sorted(json.loads((source / 'daily_coverage.json').read_text())['valid_by_day'])
    if not calendar:
        raise ValueError('empty QMT replay calendar')
    if symbol == SYMBOL and (calendar[0], calendar[-1], len(calendar)) != ('20251125', '20261124', 242):
        raise ValueError('unexpected QMT replay calendar')
    if symbol != SYMBOL:
        market_days = json.loads((source / 'calendar.json').read_text())
        if calendar != [d for d in market_days if calendar[0] <= d <= calendar[-1]]:
            raise ValueError('verified dates must be a contiguous segment of the market calendar')
    minute = pd.read_csv(source / (symbol + '_1m_full.csv'), dtype={'time': str}).set_index('time').sort_index()
    if symbol != SYMBOL:
        minute = minute.loc[minute.index.str[:8].isin(calendar)]
    minute = minute.loc[minute.index.str[8:] != '093000']
    expected_times = [stamp for day in calendar for a, b in [('093100', '113000'), ('130100', '150000')]
                      for stamp in pd.date_range(day + ' ' + a, day + ' ' + b, freq='min').strftime('%Y%m%d%H%M%S')]
    ohlc = minute[['open', 'high', 'low', 'close']]
    if (minute.index.tolist() != expected_times or not (ohlc > 0).all().all()
            or not (minute.volume >= 0).all() or not (minute.high >= ohlc.max(axis=1)).all()
            or not (minute.low <= ohlc.min(axis=1)).all()):
        raise ValueError('QMT minute coverage/OHLC does not match the verified sessions')
    daily = pd.read_pickle(source / 'daily_front.pkl')[symbol]
    raw = pd.read_pickle(source / 'candidate_daily_raw.pkl')[symbol]
    if len(daily.loc[daily.index < calendar[0]]) < 60 or not set(calendar).issubset(raw.index):
        raise ValueError('daily reference or warmup is incomplete')
    if symbol != SYMBOL:
        warmup = [d for d in market_days if d < calendar[0]][-60:]
        required_days = warmup + calendar
        if (len(warmup) != 60 or not daily.index.is_unique or not raw.index.is_unique
                or not set(required_days).issubset(daily.index) or not set(required_days).issubset(raw.index)):
            raise ValueError('QMT daily inputs omit verified sessions or warmup dates')
    regular_close = minute.groupby(minute.index.str[:8]).close.last()
    if not regular_close.sub(raw.loc[calendar].close).abs().le(.011).all():
        raise ValueError('raw minute and daily closing prices do not reconcile')
    activity = minute.groupby(minute.index.str[:8])[['volume', 'amount']].sum()
    if not (activity > 0).all().all():
        raise ValueError('QMT minute data contains a zero-activity session')
    factors = pd.read_pickle(source / 'candidate_factors.pkl')[symbol]
    actions = {str(index)[:8]: row.to_dict() for index, row in factors.iterrows()}
    for day in calendar:
        if any(actions.get(day, {}).get(key, 0) for key in ('stockBonus', 'stockGift', 'allotNum')):
            raise ValueError('replay only supports cash dividends')
    broker = Broker(None, {symbol: daily}, {symbol: minute}, {}, calendar, CAPITAL)
    broker.raw_daily = {symbol: raw}
    broker.actions = {symbol: actions}
    broker.exchanges[symbol] = SharedExchange(broker.account)
    return broker, hashes


def session_context(broker, tick, symbol=SYMBOL):
    frame = broker.snapshot(61, symbol)['adjusted']
    close = frame.close
    ranges = pd.concat([frame.high - frame.low, (frame.high - close.shift()).abs(),
                        (frame.low - close.shift()).abs()], axis=1).max(axis=1)
    ma20 = close.tail(20).mean()
    ma60 = close.tail(60).mean()
    atr = ranges.tail(14).mean()
    previous = tick['lastClose']
    strong = previous > ma60 and ma20 >= 1.1 * ma60
    return {'ma20': ma20, 'high60': close.tail(60).max(), 'high3': close.tail(3).max(), 'atr': atr,
            'previous_close': previous, 'strong': strong, 'open': tick['open'],
            'range': not strong and abs(previous / ma20 - 1) <= .08
                     and abs(tick['open'] - previous) <= .5 * atr}


def replay(args):
    symbol = getattr(args, 'symbol', SYMBOL)
    policy_module = strategy
    interim = getattr(args, 'interim', False)
    compound = interim or getattr(args, 'compound', False)
    recovery = compound or getattr(args, 'recovery', False)
    if interim:
        from Stragety.MiniQMT_Stragety.DayT import DayT_v0635_InterimReboundDayT as policy_module
    elif compound:
        from Stragety.MiniQMT_Stragety.DayT import DayT_v0634_CompoundingDayT as policy_module
    elif recovery:
        from Stragety.MiniQMT_Stragety.DayT import DayT_v0633_DrawdownRecoveryDayT as policy_module
    broker, hashes = load_broker(args.data, symbol)
    broker.slip_ticks = args.slip_ticks
    policy = policy_module.RegimePolicy(args.maturity_multiple, args.trim_atr, args.exit_atr)
    exchange = broker.exchanges[symbol]
    fees = FeeEstimate()
    pending = None
    previous_signal = None
    session = None
    decisions = []
    transitions = []
    while broker.cursor < len(broker.events):
        phase = broker.advance()
        if phase == 'PREOPEN':
            session = None
            action = broker.actions[symbol].get(broker.day, {})
            policy.reset_day(float(action.get('interest', 0)))
        if phase == 'OPEN' and pending:
            order = broker.orders[pending]
            if order.traded_volume:
                fill = broker.fills[-1]
                fill.update(cash=exchange.cash, decision_time=decisions[-1]['time'])
                policy.on_fill(fill['label'], fill['price'], fill['position'])
            broker.cancel_order(pending)
            pending = None
        if phase != 'CLOSE':
            continue
        tick = broker.ticks.get(symbol, {})
        stamp = Clock.current.isoformat()
        broker.equity.append({'time': stamp, 'price': exchange.price, 'cash': exchange.cash,
                              'shares': exchange.shares, 'equity': exchange.cash if not exchange.shares else exchange.equity})
        if tick.get('time') != Clock.time() * 1000:
            continue
        if session is None:
            session = session_context(broker, tick, symbol)
        price = tick['lastPrice']
        clock = Clock.current.strftime('%H%M%S')
        if previous_signal is None or Clock.current - previous_signal != timedelta(minutes=1):
            policy.entry_hits = 0
        previous_signal = Clock.current
        prior_trend = policy.trend_started
        prior_mature = policy.mature
        label, qty = policy.action(price, clock, exchange.shares, exchange.sellable, session, not args.no_t)
        if policy.trend_started and not prior_trend:
            transitions.append({'time': stamp, 'phase': 'trend', 'price': price, 'shares': exchange.shares})
        if policy.mature and not prior_mature:
            transitions.append({'time': stamp, 'phase': 'mature', 'price': price, 'shares': exchange.shares})
        if not qty or clock == '113000' or clock > '145600':
            continue
        limit = round(price * (1.003 if qty > 0 else .997), 2)
        reinvest = label in ('RECOVERY-ENTRY', 'BOUNCE-ENTRY', 'INTERIM-ENTRY')
        if reinvest:
            lots = int(exchange.cash // (limit * strategy.LOT))
            qty = lots * strategy.LOT
        if reinvest or (label == 'ENTRY' and policy.exited):
            while qty and qty * limit + fees.fee(limit, qty, 'BUY') > exchange.cash:
                qty -= strategy.LOT
            if not qty:
                continue
        if qty > 0 and qty * limit + fees.fee(limit, qty, 'BUY') > exchange.cash:
            continue
        if label == 'ENTRY' and broker.visible_volume[symbol] < qty:
            continue
        broker.label = label
        pending = broker.submit(symbol, qty, 'FIX', limit)
        decisions.append({'order': pending, 'time': stamp, 'label': label, 'shares': qty,
                          'price': price, 'limit': limit, 'peak': policy.peak, 'atr': session['atr'],
                          'broad_stop': policy.broad_stop, 'trim_stop': policy.trim_stop,
                          'exit_stop': policy.exit_stop, **{k: session[k] for k in ('ma20', 'high60', 'high3', 'strong')}})

    equity = pd.DataFrame(broker.equity)
    curve = pd.concat([pd.Series([CAPITAL]), equity.equity], ignore_index=True)
    fills = pd.DataFrame(broker.fills)
    final = float(curve.iloc[-1])
    result = {'symbol': symbol, 'first': broker.calendar[0], 'last': broker.calendar[-1],
              'days': len(broker.calendar), 'source_minutes': len(broker.minutes[symbol]),
              'valued_minutes': len(equity), 'initial_shares': 0, 'initial_equity': CAPITAL,
              'final_equity': final, 'final_shares': exchange.shares, 'final_cash': exchange.cash,
              'net_return': final / CAPITAL - 1, 'max_drawdown': float((1 - curve / curve.cummax()).max()),
              'fees': sum(fill['fee'] for fill in broker.fills), 'dividends': broker.action_cash,
              'fill_counts': fills.label.value_counts().to_dict() if len(fills) else {},
              'transitions': transitions,
              'sha256': hashes, 'policy_sha256': hashlib.sha256(Path(policy_module.__file__).read_bytes()).hexdigest(),
              'settings': {'slip_ticks': args.slip_ticks, 'no_t': args.no_t, 'trim_atr': args.trim_atr,
                           'exit_atr': args.exit_atr, 'maturity_multiple': args.maturity_multiple,
                           'recovery': recovery, 'compound': compound, 'interim': interim}}
    if recovery:
        result['settings'].update(recovery_drawdown=policy_module.RECOVERY_DRAWDOWN,
                                  recovery_reclaim=policy_module.RECOVERY_RECLAIM,
                                  recovery_exit_atr=policy_module.RECOVERY_EXIT_ATR)
    if compound:
        for name in ('T_RUN_ATR', 'T_PULLBACK_ATR', 'T_DISCOUNT_ATR', 'T_STOP_ATR', 'BOUNCE_SHOCK_ATR',
                     'BOUNCE_RETRACE_ATR', 'BOUNCE_TARGET_ATR', 'BOUNCE_STOP_ATR'):
            result['settings'][name.lower()] = getattr(policy_module, name)
    if interim:
        for name in ('INTERIM_SHOCK_ATR', 'INTERIM_RETRACE_ATR', 'INTERIM_TARGET_ATR', 'INTERIM_STOP_ATR'):
            result['settings'][name.lower()] = getattr(policy_module, name)
    args.output.mkdir(parents=True, exist_ok=True)
    equity.to_csv(args.output / 'equity.csv', index=False)
    fills.to_csv(args.output / 'fills.csv', index=False)
    pd.DataFrame(decisions).to_csv(args.output / 'decisions.csv', index=False)
    (args.output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'sha256'}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--symbol', default=SYMBOL, help='stock code in the verified QMT snapshot')
    parser.add_argument('--slip-ticks', type=int, default=0)
    parser.add_argument('--no-t', action='store_true')
    version = parser.add_mutually_exclusive_group()
    version.add_argument('--recovery', action='store_true', help='use v0633 deep-drawdown recovery')
    version.add_argument('--compound', action='store_true', help='use v0634 compounding')
    version.add_argument('--interim', action='store_true', help='use v0635 interim rebound')
    parser.add_argument('--maturity-multiple', type=float, default=6.0)
    parser.add_argument('--trim-atr', type=float, default=1.0)
    parser.add_argument('--exit-atr', type=float, default=2.5)
    args = parser.parse_args()
    if (args.slip_ticks < 0 or not all(math.isfinite(v) for v in (args.maturity_multiple, args.trim_atr, args.exit_atr))
            or not (args.maturity_multiple > 1 and 0 < args.trim_atr < args.exit_atr <= 4)):
        parser.error('invalid slippage or exit thresholds')
    replay(args)


if __name__ == '__main__':
    main()
