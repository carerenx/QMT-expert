"""Offline complete v0628 diagnostic: current-universe seed + shared-cash DayT.

python -m backtest.replay_v0628_qmt --data analysis/dayt_v0628_qmt_1m_20261125
No broker connections. Real strategy generators and seed admission are retained.
Minute CLOSE decisions, subsequent OPEN fills, T+1, 1% participation, FIX limits,
original timeouts; no invented intraminute OHLC path. Current universe/ST bias.
"""
import argparse
from contextlib import ExitStack
from datetime import datetime, timedelta
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

from backtest.dayt_exchange import Exchange
from Stragety.MiniQMT_Stragety.core.dayt_net_risk import FeeEstimate
from Stragety.MiniQMT_Stragety.core.dayt_seed_position import SeedPositionManager, SeedPolicy
from Stragety.MiniQMT_Stragety.core.ma5_ma20_seed_selection import calculate_ma_candidate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integrations/bigqmt_pipe/src'))
STRATEGY = ROOT / 'Stragety/MiniQMT_Stragety/DayT/DayT_v0628_NetCostRiskBudgetDayT.py'


class Clock:
    current = datetime(2025, 11, 25)
    fromtimestamp = staticmethod(datetime.fromtimestamp)
    strptime = staticmethod(datetime.strptime)

    @classmethod
    def now(cls, tz=None):
        return cls.current

    @classmethod
    def time(cls):
        return cls.current.timestamp()

    monotonic = time

    @staticmethod
    def sleep(seconds):
        raise RuntimeError('offline sleep must be bound to the exchange clock')


class SharedExchange(Exchange):
    def __init__(self, account):
        self.account = account
        super().__init__(cash=account['cash'], shares=0, rate=.00025)

    @property
    def cash(self):
        return self.account['cash']

    @cash.setter
    def cash(self, value):
        self.account['cash'] = value


class MemoryJournal:
    """Independent simulation intents; never reads/writes live seed state."""
    def acquire(self):
        pass

    def read(self):
        return None

    def write(self, payload):
        pass

    def close(self):
        pass


class Broker:
    def __init__(self, path, daily, minutes, details, calendar, initial_cash=100000.0):
        self.path = path
        self.daily = daily
        self.minutes = minutes
        self.details = details
        self.calendar = calendar
        self.account = {'cash': initial_cash}
        self.exchanges = {}
        self.orders = {}
        self.ticks = {}
        self.label = ''
        self.active_by_day = {}
        self.missing = None
        self.day = calendar[0]
        self.cursor = 0
        self.events = []
        self.equity = []
        self.fills = []
        self.actions = {}
        self.action_cash = 0.0
        self.slip_ticks = 0
        self.strict_volume = False
        self.day_cache = {}
        self.visible_volume = {}
        self._account_obj = SimpleNamespace(account_id='OFFLINE')
        self.trader = SimpleNamespace(query_stock_positions=lambda *args: self.positions(),
            query_stock_asset=lambda *args: self.asset(), query_stock_orders=lambda *args, **kwargs: list(self.orders.values()),
            query_stock_order=lambda account, oid: self.orders[oid], order_stock=self.seed_order)
        self.xtdata = SimpleNamespace(get_instrument_detail=self.detail,
            get_trading_dates=lambda market, **kwargs: [d for d in calendar if d <= kwargs.get('end_time', self.day)][-kwargs.get('count', 1):])
        for day in calendar:
            self.events.append((datetime.strptime(day + '092900', '%Y%m%d%H%M%S'), 'PREOPEN', day, ''))
            for opening, count in (('093000', 120), ('130000', 120)):
                start = datetime.strptime(day + opening, '%Y%m%d%H%M%S')
                for i in range(count):
                    close = start + timedelta(minutes=i + 1)
                    self.events.append((close - timedelta(minutes=1), 'OPEN', day, close.strftime('%Y%m%d%H%M%S')))
                    self.events.append((close, 'CLOSE', day, close.strftime('%Y%m%d%H%M%S')))

    def get_full_tick(self, codes):
        return {code: self.ticks[code] for code in codes if code in self.ticks}

    def detail(self, code):
        previous = float(self.ticks[code]['lastClose'])
        return dict(self.details[code], PriceTick=.01, UpStopPrice=round(previous * 1.1, 2), DownStopPrice=round(previous * .9, 2))

    def previous(self, code):
        return float(self.daily[code].loc[self.daily[code].index < self.day].iloc[-1].close)

    def snapshot(self, length, stock_code, **kwargs):
        frame = self.daily[stock_code].loc[self.daily[stock_code].index < self.day].tail(length).copy()
        # Daily source is current-front adjusted. Align to the observable raw prior reference.
        tick = self.ticks.get(stock_code, {})
        previous = float(tick.get('lastClose', 0) or 0)
        if previous and not frame.empty:
            fields = ['open', 'high', 'low', 'close']
            frame[fields] = frame[fields].astype(float) * (previous / float(frame.iloc[-1].close))
        return dict(adjusted=frame, raw=frame.copy(), last_complete_date=frame.index[-1])

    def load_daily_snapshot(self, length, **kwargs):
        return self.snapshot(length, **kwargs)

    def positions(self):
        return [SimpleNamespace(stock_code=code, volume=ex.shares, can_use_volume=ex.sellable,
            available=ex.sellable, open_price=0, stock_name=self.details[code]['InstrumentName'])
            for code, ex in self.exchanges.items() if ex.shares]

    def asset(self):
        market = sum(ex.shares * self.ticks[code]['lastPrice'] for code, ex in self.exchanges.items())
        return SimpleNamespace(account_id='OFFLINE', cash=self.account['cash'], market_value=market,
            total_asset=self.account['cash'] + market, m_dAvailable=self.account['cash'], m_dBalance=self.account['cash'] + market)

    def submit(self, code, signed, style, price, *args, remark=''):
        if code not in self.exchanges and self.path is not None:
            full = pd.read_csv(self.path / (code + '_1m_full.csv'), dtype={'time': str}).set_index('time').sort_index()
            self.minutes[code] = full.loc[full.index.str[8:12] != '0930']
        ex = self.exchanges.setdefault(code, SharedExchange(self.account))
        if ex.day != self.day:
            ex.day = self.day
            ex.sellable = ex.shares
        local = ex.submit(int(signed), price, self.label)
        order = ex.orders[local]
        oid = len(self.orders) + 1
        order.order_id = oid
        order.order_sysid = str(oid)
        order.stock_code = code
        order.order_remark = remark
        order.order_type = 23 if signed > 0 else 24
        order.local_id = local
        self.orders[oid] = order
        return oid

    def seed_order(self, account, code, kind, quantity, price_type, price, strategy, remark):
        self.label = 'SEED'
        return self.submit(code, quantity, 'FIX', price, remark=remark)

    def cancel_order(self, oid):
        order = self.orders[oid]
        self.exchanges[order.stock_code].cancel(order.local_id)

    def sleep(self, seconds):
        deadline = Clock.current + timedelta(seconds=seconds)
        while self.cursor < len(self.events) and self.events[self.cursor][0] <= deadline:
            self.advance()
        Clock.current = deadline

    def advance(self):
        stamp, phase, self.day, key = self.events[self.cursor]
        self.cursor += 1
        Clock.current = stamp
        if phase == 'PREOPEN':
            self.day_cache = {}
            self.visible_volume = {}
            for code, ex in self.exchanges.items():
                rows = self.minutes[code].loc[self.day + '000000':self.day + '235959']
                raw = self.raw_daily[code]
                if ex.shares and self.day in raw.index and float(raw.loc[self.day].volume) > 0 and len(rows) != 240:
                    raise RuntimeError('incomplete held-symbol minute session: ' + code + ' ' + self.day)
                action = self.actions.get(code, {}).get(self.day, {})
                if action and ex.shares:
                    if float(action.get('allotNum', 0)):
                        raise RuntimeError('rights issue needs a subscription model: ' + code)
                    dividend = ex.shares * float(action.get('interest', 0)) * .8
                    ex.cash += dividend
                    self.action_cash += dividend
                    multiplier = 1 + float(action.get('stockBonus', 0)) + float(action.get('stockGift', 0))
                    ex.shares = int(round(ex.shares * multiplier))
                ex.sellable = ex.shares
                ex.day = self.day
            return phase
        field = 'open' if phase == 'OPEN' else 'close'
        active = set(self.active_by_day.get(self.day, [])) | set(self.exchanges)
        for code in active:
            frame = self.minutes[code]
            if code not in self.day_cache:
                rows = frame.loc[self.day + '000000':self.day + '235959']
                prior = self.raw_daily[code].loc[self.raw_daily[code].index < self.day]
                self.day_cache[code] = (rows.to_dict('index'), float(prior.iloc[-1].close),
                                        float(rows.iloc[0].open) if len(rows) else 0)
            rows, previous, first_open = self.day_cache[code]
            if key not in rows:
                continue
            row = rows[key]
            price = float(row[field])
            if price <= 0 or row['volume'] <= 0:
                if self.strict_volume and phase=='CLOSE':
                    self.visible_volume[code] = 0
                continue
            action = self.actions.get(code, {}).get(self.day, {})
            if action:
                previous = (previous - float(action.get('interest', 0))) / (1 + float(action.get('stockBonus', 0)) + float(action.get('stockGift', 0)))
            self.ticks[code] = dict(time=stamp.timestamp() * 1000, lastPrice=price, open=first_open,
                lastClose=previous, high=price, low=price, volume=1, amount=1,
                askPrice=[price], bidPrice=[price])
            ex = self.exchanges.get(code)
            if ex is None:
                if phase == 'CLOSE':
                    self.visible_volume[code] = float(row['volume'])
                continue
            if phase == 'OPEN':
                count = len(ex.fills)
                locked = abs(price / previous - 1) >= .095
                pending = [o for o in ex.orders.values() if o.order_status in (50, 55)]
                signed_tick = self.slip_ticks * .01 * (1 if pending and pending[0].signed_quantity > 0 else -1)
                volume = self.visible_volume.get(code, 0)
                if self.strict_volume:
                    volume = min(volume,row['volume'])
                ex.opening(self.day, stamp.isoformat(), round(price + signed_tick, 2), volume * 100, one_sided_limit=locked)
                for fill in ex.fills[count:]:
                    order = self.orders[fill['order']]
                    expected = FeeEstimate().fee(order.traded_price, order.traded_volume, 'BUY' if order.signed_quantity > 0 else 'SELL')
                    extra = expected - order.fee
                    ex.cash -= extra
                    order.fee = expected
                    self.fills.append(dict(fill, stock_code=code, fee=fill['fee'] + extra,
                                           cash=ex.cash, order=order.order_id))
            else:
                ex.close(price)
                self.visible_volume[code] = float(row['volume'])
        return phase


class Selector:
    def __init__(self, broker, potential, coverage, universe):
        self.broker = broker
        self.potential = potential
        self.coverage = coverage
        self.universe = universe
        self.by_day = {}
        self.minimum_cost = {}
        for code, days in potential.items():
            for day in days:
                self.by_day.setdefault(day, []).append(code)

    def request(self, today):
        pass

    def snapshot(self, today):
        if self.coverage.get(today, 0) / self.universe < .95:
            return None
        selected = []
        if any(runner.has_open_legs() for runner in self.portfolio.runners.values()):
            return {'completed_at': Clock.time(), 'codes': []}
        free_cash = self.broker.account['cash'] - self.portfolio.reserved_cash(None)
        if free_cash < self.portfolio.seed.policy.minimum_free_cash:
            return {'completed_at': Clock.time(), 'codes': []}
        state = self.portfolio.seed.state
        baseline = state['baseline_cash']
        policy = self.portfolio.seed.policy
        baseline = free_cash if baseline is None else baseline
        remaining = max(0, baseline * policy.total_fraction - state['spent'])
        codes = self.by_day.get(today, [])
        for code in codes:
            cost_key = (today, code)
            if cost_key not in self.minimum_cost:
                low = float(self.broker.raw_daily[code].loc[today].low)
                self.minimum_cost[cost_key] = low * 100 * 1.001 + 5 if low > 0 else 0
        # Only short-circuit if NO unattempted candidate can possibly fill.
        # Otherwise retain unaffordable names in ranking: the real queue may
        # spend this scan on one of them instead of reaching a cheaper name.
        if all(code in state['attempts'] or remaining < self.minimum_cost[(today, code)] for code in codes):
            return {'completed_at': Clock.time(), 'codes': []}
        needed = []
        affordable_match = False
        budget = min(remaining, free_cash, baseline * policy.symbol_fraction)
        for code in codes:
            if code in state['attempts'] or budget < self.minimum_cost[(today, code)]:
                continue
            name = str(self.broker.details.get(code, {}).get('InstrumentName') or '')
            if name and ('ST' in name.upper() or '\u9000' in name):
                continue
            if code not in self.broker.minutes:
                needed.append(code)
                continue
            tick = self.broker.ticks.get(code, {})
            price = float(tick.get('lastPrice', 0))
            if (price <= 0 or budget < price * 100 * 1.001 + 5
                    or price > float(tick.get('lastClose', 0)) * 1.02
                    or Clock.time() - float(tick.get('time', 0)) / 1000 > 10):
                continue
            history = self.broker.snapshot(60, code)['adjusted']
            candidate = calculate_ma_candidate(history.to_dict('records'), price)
            if candidate and candidate['matched']:
                affordable_match = True
        if needed:
            self.broker.missing = {'day': today, 'code': needed[0], 'codes': needed, 'purpose': 'fundable candidates', 'remaining': remaining}
            return None
        if not affordable_match:
            return {'completed_at': Clock.time(), 'codes': []}
        ranking_needed = []
        for code in codes:
            name = str(self.broker.details.get(code, {}).get('InstrumentName') or '')
            if name and ('ST' in name.upper() or '\u9000' in name):
                continue
            if code not in self.broker.minutes:
                ranking_needed.append(code)
                continue
            if code not in self.broker.ticks:
                continue
            history = self.broker.snapshot(60, code)['adjusted']
            price = self.broker.ticks[code]['lastPrice']
            candidate = calculate_ma_candidate(history.to_dict('records'), price)
            if candidate and candidate['matched']:
                selected.append((candidate['gap_pct'], code))
        if ranking_needed:
            eligible_known = sorted((gap, code) for gap, code in selected if code not in state['attempts'])
            if eligible_known:
                top_gap, top_code = eligible_known[0]
                tick = self.broker.ticks[top_code]
                top_price = tick['lastPrice']
                top_can_fill = (top_price * 100 * 1.001 + 5 <= budget
                    and top_price <= tick['lastClose'] * 1.02
                    and Clock.time() - tick['time'] / 1000 <= 10)
                blockers = ranking_needed if top_can_fill else []
                if blockers:
                    self.broker.missing = {'day': today, 'code': blockers[0], 'codes': blockers,
                        'purpose': 'unfundable names could outrank fundable first choice', 'remaining': remaining}
                    return None
        return {'completed_at': Clock.time(), 'codes': [code for _, code in sorted(selected)], 'coverage': {}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--slip-ticks', type=int, choices=(0, 1), default=0)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--strategy', type=Path, help='Run a compatible DayT strategy instead of v0628')
    parser.add_argument('--initial-cash', type=float, default=100000.)
    parser.add_argument('--minimum-seed-cash', type=float, help='Override the strategy cash threshold for this replay')
    parser.add_argument('--seed-cash-fractions', type=float, nargs=2, metavar=('TOTAL', 'SYMBOL'),
                        help='Offline fixed-amount control using total and per-symbol baseline cash fractions')
    parser.add_argument('--seed-only', action='store_true', help='Run automatic seed admission, then hold without DayT legs')
    parser.add_argument('--t-only-symbol', help='Start with one settled holding and disable automatic seed admission')
    parser.add_argument('--initial-shares', type=int, default=0)
    parser.add_argument('--protect-last-lot', action='store_true', help='Offline v0680 reverse sell cap')
    parser.add_argument('--overnight', choices=['restore','dip','gate','trim','ma20'])
    parser.add_argument('--strict-volume', action='store_true')
    parser.add_argument('--trend-campaign-atr', type=float, help='Research trend exit overlay for one settled holding')
    args = parser.parse_args()
    if not math.isfinite(args.initial_cash) or args.initial_cash <= 0:
        parser.error('--initial-cash must be positive and finite')
    symbol = args.t_only_symbol
    overnight = None
    if args.overnight:
        if not args.protect_last_lot or args.initial_shares!=200:
            parser.error('--overnight requires --protect-last-lot and 200 initial shares')
        from Stragety.MiniQMT_Stragety.DayT.DayT_v0681_Overnight import Overnight
        overnight = Overnight(args.overnight)
    if args.protect_last_lot and (not symbol or args.strategy or args.trend_campaign_atr is not None):
        parser.error('--protect-last-lot requires the default single-stock v0628 replay')
    strategy_path = args.strategy or STRATEGY
    if symbol and (args.seed_only or args.initial_shares <= 0 or args.minimum_seed_cash is not None
                   or args.seed_cash_fractions is not None):
        parser.error('--t-only-symbol requires positive --initial-shares and cannot use seed options')
    if not symbol and args.initial_shares:
        parser.error('--initial-shares requires --t-only-symbol')
    if args.trend_campaign_atr is not None and (
            not symbol or not math.isfinite(args.trend_campaign_atr) or args.trend_campaign_atr <= 0):
        parser.error('--trend-campaign-atr requires one settled holding and a positive finite multiplier')
    if (symbol or args.strategy or args.seed_only or args.initial_cash != 100000.
            or args.minimum_seed_cash is not None or args.seed_cash_fractions is not None) and args.output is None:
        parser.error('--output is required for a custom scenario')
    out = args.data
    coverage = json.loads((out / 'daily_coverage.json').read_text())
    calendar = sorted(coverage['valid_by_day'])
    if not symbol and any(n / coverage['universe'] < .95 for n in coverage['valid_by_day'].values()):
        raise RuntimeError('full-period daily coverage below 95%; do not report this as a valid replay')
    potential = {symbol: calendar} if symbol else json.loads((out / 'candidate_superset.json').read_text())
    details = json.loads((out / 'candidate_details.json').read_text(encoding='utf-8'))
    daily = pd.read_pickle(out / 'daily_front.pkl')
    factors = pd.read_pickle(out / 'candidate_factors.pkl')
    minutes = {}
    audit = {}
    for code in potential:
        name = str(details.get(code, {}).get('InstrumentName') or '')
        if not symbol and (not name or 'ST' in name.upper() or '\u9000' in name):
            continue
        if not (out / (code + '_1m_full.csv')).exists():
            continue
        if code not in factors:
            continue
        f = pd.read_csv(out / (code + '_1m_full.csv'), dtype={'time': str}).set_index('time').sort_index()
        f = f.loc[f.index.str[8:12] != '0930']
        valid_times = {(datetime(2000, 1, 1, hour, minute) + timedelta(minutes=i + 1)).strftime('%H%M%S')
                       for hour, minute in ((9, 30), (13, 0)) for i in range(120)}
        if not f.index.str[8:].isin(valid_times).all() or f[['open', 'high', 'low', 'close', 'volume']].isna().any().any():
            raise RuntimeError('invalid minute timestamps or missing values: ' + code)
        if f.index.has_duplicates or not ((f[['open', 'high', 'low', 'close']] > 0).all().all()
                and (f.high >= f[['open', 'close']].max(axis=1)).all() and (f.low <= f[['open', 'close']].min(axis=1)).all()):
            raise RuntimeError('invalid minute OHLC: ' + code)
        groups = f.groupby(f.index.str[:8]).size().to_dict()
        bad = [day for day in potential[code] if groups.get(day) != 240]
        if bad:
            raise RuntimeError('candidate minute gaps: ' + code + str(bad))
        minutes[code] = f.loc[f.index.str[:8].isin(potential[code])].copy()
        audit[code] = {'rows': len(f), 'candidate_days': len(potential[code])}
    spec = importlib.util.spec_from_file_location('dayt_offline_strategy', strategy_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    broker = Broker(out, daily, minutes, details, calendar, args.initial_cash)
    broker.raw_daily = pd.read_pickle(out / 'candidate_daily_raw.pkl')
    broker.actions = {code: {str(index)[:8]: row.to_dict() for index, row in frame.iterrows()}
                      for code, frame in factors.items()}
    broker.slip_ticks = args.slip_ticks
    broker.strict_volume = args.strict_volume
    initial_equity = args.initial_cash
    hold_cash = args.initial_cash
    hold_shares = args.initial_shares
    campaign = None
    campaign_day = ''
    campaign_transitions = []
    if args.trend_campaign_atr is not None:
        from Stragety.MiniQMT_Stragety.DayT import DayT_v0631_TrendCampaignDayT as campaign_policy
        campaign = campaign_policy.TrendCampaign(args.trend_campaign_atr)
    if symbol:
        if symbol not in minutes or not details.get(symbol, {}).get('InstrumentName'):
            raise RuntimeError('settled holding needs verified minute data, instrument and factors: ' + symbol)
        if len(daily[symbol].loc[daily[symbol].index < calendar[0]]) < 60:
            raise RuntimeError('settled holding needs at least 60 completed warmup sessions')
        initial_equity += hold_shares * float(minutes[symbol].iloc[0].open)
        exchange = SharedExchange(broker.account)
        exchange.shares = exchange.sellable = hold_shares
        broker.exchanges[symbol] = exchange
    for code in minutes:
        for day in potential[code]:
            broker.active_by_day.setdefault(day, []).append(code)
    out = args.output or out / ('base' if args.slip_ticks == 0 else 'stress_1tick')
    out.mkdir(parents=True, exist_ok=True)
    (out / 'minute_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    logs = []
    log_start = 0
    failures = []
    def log(message):
        logs.append(str(message))
        if any(marker in str(message) for marker in ('[ERROR]', '[SEED-ERROR]', 'worker stopped')):
            failures.append(str(message))
    class Factory:
        def __new__(cls):
            return broker
        load_daily_snapshot = staticmethod(lambda symbol_conn, *args, **kwargs: broker.snapshot(*args, **kwargs))
    with ExitStack() as stack:
        for obj, name, value in [(mod, 'MiniQMTConnector', Factory), (mod, '_time', Clock),
                (mod, 'datetime', Clock), (Clock, 'sleep', broker.sleep), (mod, '_log', log),
                (mod, '_log_file_only', log), (mod, 'set_global_conn', lambda *args: None),
                (mod, 'ACCOUNT', 'OFFLINE'), (mod.cfg, 'now_hms', lambda: Clock.current.strftime('%H:%M:%S')),
                (mod, 'order_shares', broker.submit),
                (mod, 'get_trade_detail_data', lambda account, kind, field: [broker.asset()] if field == 'ACCOUNT' else [mod.MockPosition(p) for p in broker.positions()])]:
            stack.enter_context(patch.object(obj, name, value))
        portfolio = mod.PortfolioRunner(False)
        minimum_cash = mod.SEED_MINIMUM_FREE_CASH if args.minimum_seed_cash is None else args.minimum_seed_cash
        cash_fractions = args.seed_cash_fractions or (mod.SEED_TOTAL_CASH_FRACTION,
                                                     mod.SEED_SYMBOL_CASH_FRACTION)
        seed_policy = SeedPolicy(*cash_fractions, minimum_free_cash=minimum_cash)
        portfolio.seed = SeedPositionManager(MemoryJournal(), seed_policy, False, log)
        stack.callback(portfolio.seed.close)
        stack.callback(lambda: [task.close() for task, _ in list(portfolio.tasks.values())])
        if not symbol:
            portfolio._seed_selector = Selector(broker, potential, coverage['valid_by_day'], coverage['universe'])
            portfolio._seed_selector.portfolio = portfolio
        original_submit = mod.StrategyRunner._submit_order
        if args.protect_last_lot:
            from Stragety.MiniQMT_Stragety.DayT.DayT_v0680_LastLot import protected_size
            original_size = mod.calculate_rev_t_sell_shares
            def capped(base_can_use, lot_size, fraction):
                planned = original_size(base_can_use,lot_size,fraction)
                return protected_size(planned,base_can_use,lot_size)
            stack.enter_context(patch.object(mod,'calculate_rev_t_sell_shares',capped))
        manage_extra = args.overnight in ('trim','ma20')
        if manage_extra:
            from Stragety.MiniQMT_Stragety.DayT.DayT_v0683_Surplus import exit_quantity
        extra = False
        if args.overnight=='gate' or manage_extra:
            from Stragety.MiniQMT_Stragety.DayT.DayT_v0682_CashGate import can_restore
            sizing = mod.StrategyRunner._new_t_shares
            def guarded(runner,price,side):
                qty = sizing(runner,price,side)
                if side=='SELL' and qty and not can_restore(price,qty,exchange.cash):
                    return 0
                return qty
            stack.enter_context(patch.object(mod.StrategyRunner,'_new_t_shares',guarded))
        def submit(runner, shares, price, label, style='COMPETE'):
            broker.label = label
            return original_submit(runner, shares, price, label, style)
        stack.enter_context(patch.object(mod.StrategyRunner, '_submit_order', submit))
        ladder_submit = getattr(mod.StrategyRunner, '_submit_ladder_order', None)
        if ladder_submit is not None:
            def submit_ladder(runner, qty, price):
                broker.label = 'LADDER-EXIT'
                return ladder_submit(runner, qty, price)

            stack.enter_context(patch.object(mod.StrategyRunner, '_submit_ladder_order', submit_ladder))
        while broker.cursor < len(broker.events):
            phase = broker.advance()
            if symbol and phase == 'PREOPEN':
                if overnight:
                    overnight.prepare(exchange.shares,broker.fills)
                    extra = manage_extra and exchange.shares>200
                    if extra:
                        assert not any(o.order_status in (50,55) for o in exchange.orders.values())
                        closes = daily[symbol].close
                        completed = closes.loc[closes.index<broker.day].tail(20)
                        assert len(completed)==20 and completed.gt(0).all()
                        trim = exit_quantity(args.overnight,exchange.shares,completed)
                    if overnight.sale is not None:
                        assert exchange.shares==100
                        assert not any(o.order_status in (50,55) for o in exchange.orders.values())
                action = broker.actions[symbol].get(broker.day, {})
                hold_cash += hold_shares * float(action.get('interest', 0)) * .8
                hold_shares = int(round(hold_shares * (1 + float(action.get('stockBonus', 0))
                                                       + float(action.get('stockGift', 0)))))
            if phase != 'CLOSE':
                continue
            if not symbol:
                portfolio._scan_seed(Clock.monotonic(), Clock.now(), True)
            if broker.missing:
                (out / 'missing_minutes.json').write_text(json.dumps(broker.missing), encoding='utf-8')
                (out / 'replay.log').write_text('\n'.join(logs), encoding='utf-8')
                raise RuntimeError('more candidate minutes required: ' + str(broker.missing))
            if campaign is not None:
                tick = broker.ticks.get(symbol, {})
                if tick.get('time') == Clock.time() * 1000:
                    if campaign_day != broker.day:
                        campaign.prepare_day(broker.snapshot(80, symbol)['adjusted'],
                                             broker.actions[symbol].get(broker.day, {}))
                        campaign_day = broker.day
                    if campaign.pending_order is not None:
                        broker.cancel_order(campaign.pending_order)
                        campaign.pending_order = None
                    prior_phase = campaign.phase
                    price = tick['lastPrice']
                    exchange = broker.exchanges[symbol]
                    campaign.observe(price, exchange.shares,
                                     any(runner.has_open_legs() for runner in portfolio.runners.values()))
                    if prior_phase != campaign.phase:
                        campaign_transitions.append(dict(time=Clock.current.isoformat(), phase=campaign.phase,
                                                         price=price, peak=campaign.peak, stop=campaign.stop,
                                                         shares=exchange.shares))
                    can_submit = '09:31:00' <= Clock.current.strftime('%H:%M:%S') <= '14:56:00'
                    if can_submit and campaign.phase == 'exit' and exchange.sellable >= 100:
                        broker.label = 'TREND-EXIT'
                        campaign.pending_order = broker.submit(
                            symbol, -(exchange.sellable // 100 * 100), 'FIX', round(price * .997, 2))
                    elif campaign.phase == 'entry':
                        if not campaign.strong or price <= campaign.breakout:
                            campaign.phase = 'cash'
                        elif can_submit:
                            broker.label = 'TREND-ENTRY'
                            limit = round(price * 1.003, 2)
                            lots_affordable = int(max(0, exchange.cash - 5) / (limit * 1.001 * 100))
                            quantity = min(args.initial_shares // 100, lots_affordable) * 100
                            if quantity:
                                campaign.pending_order = broker.submit(symbol, quantity, 'FIX', limit)
            if overnight and (overnight.sale is not None or extra):
                if overnight.pending is not None:
                    broker.cancel_order(overnight.pending)
                    overnight.pending = None
                tick = broker.ticks.get(symbol,{})
                if Clock.current.strftime('%H%M')=='0935' and tick.get('time')==Clock.time()*1000:
                    if extra:
                        if trim:
                            broker.label = 'SURPLUS'
                            limit = round(tick['lastPrice']*.997,2)
                            overnight.pending = broker.submit(symbol,-trim,'FIX',limit)
                    else:
                        limit = overnight.limit(tick['lastPrice'],exchange.cash)
                        if limit is not None:
                            broker.label = 'OVERNIGHT'
                            overnight.pending = broker.submit(symbol,100,'FIX',limit)
            elif not args.seed_only and (campaign is None or campaign.phase == 'dayt'):
                portfolio.refresh_holdings(Clock.monotonic())
                portfolio._run_due_tasks(Clock.monotonic())
            asset = broker.asset()
            mark = {'time': Clock.current.isoformat(), 'equity': asset.total_asset, 'cash': asset.cash}
            if symbol:
                mark['hold_equity'] = hold_cash + hold_shares * broker.ticks[symbol]['lastPrice']
            broker.equity.append(mark)
            if Clock.current.strftime('%H:%M:%S') == '15:00:00':
                # Only append today's diagnostics during long continuous replays.
                with (out / 'replay.log').open('w' if broker.day == calendar[0] else 'a', encoding='utf-8') as stream:
                    stream.write('\n'.join(logs[log_start:]) + '\n')
                log_start = len(logs)
                print(broker.day, 'equity', round(asset.total_asset, 2), 'fills', len(broker.fills), flush=True)
            if failures or portfolio.order_uncertain:
                (out / 'replay.log').write_text('\n'.join(logs), encoding='utf-8')
                raise RuntimeError('strategy execution failure; inspect diagnostic log')
        for task, _ in portfolio.tasks.values():
            task.close()
        portfolio.seed.close()
    pd.DataFrame(broker.equity).to_csv(out / 'equity.csv', index=False)
    pd.DataFrame(broker.fills).to_csv(out / 'fills.csv', index=False)
    (out / 'replay.log').write_text('\n'.join(logs), encoding='utf-8')
    equity = pd.Series([initial_equity] + [row['equity'] for row in broker.equity])
    scope = 'single pre-held symbol without seed admission' if symbol else 'current-universe diagnostic; survivorship bias'
    result = {'source': coverage.get('minute_source', 'QMT Pipe'), 'scope': scope,
        'start': calendar[0], 'end': calendar[-1], 'initial_cash': args.initial_cash,
        'initial_shares': args.initial_shares, 'initial_equity': initial_equity,
        'seed_only': args.seed_only, 'minimum_free_cash': seed_policy.minimum_free_cash,
        'seed_cash_fractions': [seed_policy.total_fraction, seed_policy.symbol_fraction],
        'final_equity': float(equity.iloc[-1]), 'net_profit': float(equity.iloc[-1] - initial_equity),
        'return': float(equity.iloc[-1] / initial_equity - 1), 'max_drawdown': float((1 - equity / equity.cummax()).max()),
        'fills': len(broker.fills), 'fees': sum(fill['fee'] for fill in broker.fills),
        'slip_ticks': args.slip_ticks, 'dividends_after_assumed_20pct_tax': broker.action_cash,
        'positions': [vars(p) for p in broker.positions()], 'seed_state': portfolio.seed.state,
        'completed_t_cycles': sum(runner.total_t_days for runner in portfolio.runners.values()),
        'strategy_sha256': hashlib.sha256(strategy_path.read_bytes()).hexdigest()}
    if symbol:
        hold = pd.Series([initial_equity] + [row['hold_equity'] for row in broker.equity])
        if overnight:
            result.update(overnight=args.overnight, recovery_days=overnight.days)
        result.update(symbol=symbol, protect_last_lot=args.protect_last_lot, strict_volume=args.strict_volume,
                      hold_final_equity=float(hold.iloc[-1]),
                      hold_return=float(hold.iloc[-1] / initial_equity - 1),
                      hold_max_drawdown=float((1 - hold / hold.cummax()).max()),
                      incremental_vs_hold=float(equity.iloc[-1] - hold.iloc[-1]))
        if campaign is not None:
            result.update(trend_campaign_atr=campaign.atr_multiple, trend_transitions=campaign_transitions,
                          trend_final_phase=campaign.phase,
                          trend_policy_sha256=hashlib.sha256(Path(campaign_policy.__file__).read_bytes()).hexdigest())
        (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=True), flush=True)
        return
    shadow_cash = args.initial_cash
    shadow_shares = {}
    for day in calendar:
        for code, quantity in list(shadow_shares.items()):
            action = broker.actions.get(code, {}).get(day, {})
            shadow_cash += quantity * float(action.get('interest', 0)) * .8
            shadow_shares[code] = int(round(quantity * (1 + float(action.get('stockBonus', 0)) + float(action.get('stockGift', 0)))))
        for fill in broker.fills:
            if fill['label'] == 'SEED' and fill['time'][:10].replace('-', '') == day:
                shadow_cash -= fill['shares'] * fill['price'] + fill['fee']
                shadow_shares[fill['stock_code']] = shadow_shares.get(fill['stock_code'], 0) + fill['shares']
    shadow_equity = shadow_cash + sum(quantity * broker.ticks[code]['lastPrice'] for code, quantity in shadow_shares.items())
    result['same_seed_fills_buy_and_hold_equity'] = shadow_equity
    result['incremental_vs_holding_same_seed_fills'] = result['final_equity'] - shadow_equity
    (out / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    main()
