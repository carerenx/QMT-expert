"""python -m backtest.dayt_0646 prepare | base | test. Offline only."""
import json
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

SRC = Path('analysis/dayt_v0628_qmt_1m_20261125')
OUT = Path('output/dayt_1216')
LOCAL = Path(r'D:\BaiduNetdiskDownload\1463.A数据\A股_分时数据_复盘大师\1分钟_沪深_按年汇总')
CODES = ['601869.SH', '600498.SH', '000002.SZ', '000012.SZ', '600343.SH']


CHECK = ['000547.SZ', '600345.SH', '600391.SH', '000559.SZ', '600435.SH']


def prepare(holdout=None, group='holdout'):
    codes = holdout or CODES + CHECK
    raw = pd.read_pickle(SRC / 'candidate_daily_raw.pkl')
    front = pd.read_pickle(SRC / 'daily_front.pkl')
    factors = pd.read_pickle(SRC / 'candidate_factors.pkl')
    calendar = json.loads((SRC / 'calendar.json').read_text())
    expected = [t for start in ['09:31', '13:01']
                for t in pd.date_range('20250101 ' + start, periods=120, freq='min').strftime('%H%M%S')]
    for name, start, end in [('local', '20250101', '20251124'), ('recent', '20251125', '20261124')]:
        if holdout and name == 'local':
            continue
        days = sorted(d for d in calendar if start <= d <= end)
        assert len(days) == (216 if name == 'local' else 242), (days[:1], days[-1:], len(days))
        path = OUT / (group if holdout else name)
        path.mkdir(parents=True, exist_ok=True)
        for code in codes:
            ticker = code[-2:].lower() + code[:6]
            f = pd.read_csv(LOCAL / '2025_1min' / (ticker + '_2025.txt'), header=0,
                            names=['ticker','day','minute','open','high','low','close','volume'],
                            dtype={'day': str, 'minute': str})
            assert f.ticker.eq(ticker).all()
            f.index = f.day + f.minute + '00'
            f = f[['open','high','low','close','volume']]
            if name == 'recent':
                q = pd.read_csv(SRC / (code + '_1m_full.csv'), dtype={'time': str}).set_index('time')
                f = pd.concat([f[f.index < '20251216'], q[q.index >= '20251216'][f.columns]])
                assert not factors[code].reindex(days)[['stockGift','stockBonus','allotNum']].fillna(0).any().any()
            f = f[f.index.str[:8].isin(days) & (f.index.str[8:] != '093000')].sort_index()
            assert list(f.index) == [d + t for d in days for t in expected], code
            assert (f.volume >= 0).all() and (f.low > 0).all()
            for field in ['open','close']:
                assert f[field].between(f.low, f.high).all()
            daily = f.groupby(f.index.str[:8])
            assert daily.volume.sum().gt(0).all()
            assert (daily.close.last() - raw[code].loc[days].close).abs().le(.011).all(), code
            assert len(front[code].loc[front[code].index < days[0]]) >= 60
            f.to_csv(path / (code + '_1m_full.csv'), index_label='time')
            print(name, code, days[0], days[-1], len(f))
        for key, data in [('daily_front', front), ('candidate_daily_raw', raw), ('candidate_factors', factors)]:
            pd.to_pickle({c: data[c].loc[data[c].index.astype(str) >= '20240902'] for c in codes}, path / (key + '.pkl'))
        (path / 'candidate_details.json').write_bytes((SRC / 'candidate_details.json').read_bytes())
        (path / 'daily_coverage.json').write_text(json.dumps(dict(valid_by_day=dict.fromkeys(days, len(codes)),
            minute_source='local to 20251215, frozen QMT thereafter')))


def run(job):
    name, code, slip, mode = job
    source = OUT / name
    dest = source / (code + '_' + mode + str(slip))
    dest.mkdir(exist_ok=True)
    if mode == 'base':
        with (dest / 'stdout.txt').open('w') as log:
            subprocess.run([sys.executable, '-m', 'backtest.replay_v0628_qmt', '--data', str(source),
                '--output', str(dest), '--t-only-symbol', code, '--initial-shares', '200',
                '--initial-cash', '2141.58', '--slip-ticks', str(slip)], stdout=log, check=True)
    else:
        replay(source, dest, code, slip, mode)


def replay(source, dest, code, slip, mode):
    from backtest.replay_v0628_qmt import Broker, SharedExchange, Clock
    from Stragety.MiniQMT_Stragety.DayT.DayT_v0646_TrendInventoryDayT import TrendInventory
    if mode in ('dynamic', 'dynamicT'):
        from Stragety.MiniQMT_Stragety.DayT.DayT_v0651_DynamicCoreDayT import DynamicCore
        policy = DynamicCore(mode == 'dynamicT')
    elif mode in ('core', 'coreT'):
        from Stragety.MiniQMT_Stragety.DayT.DayT_v0650_CoreLotDayT import CoreLot
        policy = CoreLot(mode == 'coreT')
    elif mode in ('strong', 'strongT'):
        from Stragety.MiniQMT_Stragety.DayT.DayT_v0649_StrongRecoveryDayT import StrongRecovery
        policy = StrongRecovery(mode == 'strongT')
    elif mode in ('trail', 'trailT'):
        from Stragety.MiniQMT_Stragety.DayT.DayT_v0648_TrailingCoreDayT import TrailingCore
        policy = TrailingCore(mode == 'trailT')
    elif mode in ('breakout', 'breakoutT'):
        from Stragety.MiniQMT_Stragety.DayT.DayT_v0647_BreakoutDayT import BreakoutInventory
        policy = BreakoutInventory(mode == 'breakoutT')
    else:
        policy = TrendInventory(mode != 'trend', mode == 'guard')
    days = sorted(json.loads((source / 'daily_coverage.json').read_text())['valid_by_day'])
    frame = pd.read_csv(source / (code + '_1m_full.csv'), dtype={'time': str}).set_index('time')
    frame = frame.loc[frame.index.str[:8].isin(days)]
    assert len(frame) == 240 * len(days) and frame.index[0][:8] == days[0]
    broker = Broker(None, pd.read_pickle(source / 'daily_front.pkl'), {code: frame}, {}, days, 2141.58)
    broker.raw_daily = pd.read_pickle(source / 'candidate_daily_raw.pkl')
    actions = pd.read_pickle(source / 'candidate_factors.pkl')[code].to_dict('index')
    broker.actions = {code: actions}
    broker.slip_ticks = slip
    ex = SharedExchange(broker.account)
    broker.exchanges[code] = ex
    ex.shares = 200
    initial = 2141.58 + 200 * frame.open.iloc[0]
    pending = None
    curve = []
    today = None
    while broker.cursor < len(broker.events):
        if broker.advance() != 'CLOSE':
            continue
        tick = broker.ticks.get(code, {})
        if pending:
            order = broker.orders[pending]
            broker.cancel_order(pending)
            # This policy only has one live order. Broker retains the global ID and fill history.
            assert order.order_status not in (50, 55)
            del ex.orders[order.local_id]
            if order.label == 'T-sell' and order.traded_volume:
                policy.sale = order.traded_price
            pending = None
        curve.append((Clock.current, ex.equity, ex.shares))
        if tick.get('time') != Clock.time() * 1000:
            broker.visible_volume[code] = 0
            continue
        if today != broker.day:
            today = broker.day
            policy.prepare(broker.snapshot(60, code)['adjusted'])
        price = tick['lastPrice']
        qty = policy.decide(Clock.current.hour * 100 + Clock.current.minute, price, tick['open'],
                            ex.shares, ex.sellable, ex.cash)
        if qty:
            broker.label = 'trend'
            if policy.target == 200 and qty < 0:
                broker.label = 'T-sell'
            elif policy.sale and qty > 0:
                broker.label = 'T-buy'
            limit = round(price * (1.003 if qty > 0 else .997), 2)
            pending = broker.submit(code, qty, 'FIX', limit)
    equity = pd.DataFrame(curve, columns=['time', 'equity', 'shares'])
    values = pd.Series([initial] + equity.equity.tolist())
    equity.to_csv(dest / 'equity.csv', index=False)
    pd.DataFrame(broker.fills).to_csv(dest / 'fills.csv', index=False)
    assert ex.shares == 200 + sum(f['shares'] for f in broker.fills)
    assert abs(ex.cash - 2141.58 - broker.action_cash +
               sum(f['shares'] * f['price'] + f['fee'] for f in broker.fills)) < .001
    result = {'initial_equity': initial, 'return': ex.equity / initial - 1, 'max_drawdown': (1 - values / values.cummax()).max(),
              'final_equity': ex.equity, 'fills': len(broker.fills), 'shares': ex.shares,
              't_sales': sum(f['label'] == 'T-sell' for f in broker.fills)}
    (dest / 'result.json').write_text(json.dumps(result, indent=2))


def offsets():
    source = OUT / 'recent'
    coverage = json.loads((source / 'daily_coverage.json').read_text())
    days = sorted(coverage['valid_by_day'])
    code = CODES[0]
    jobs = []
    for offset in [20, 60, 120]:
        name = 'offset' + str(offset)
        path = OUT / name
        path.mkdir(exist_ok=True)
        for file in ['daily_front.pkl', 'candidate_daily_raw.pkl', 'candidate_factors.pkl',
                     'candidate_details.json', code + '_1m_full.csv']:
            (path / file).write_bytes((source / file).read_bytes())
        coverage['valid_by_day'] = dict.fromkeys(days[offset:], 1)
        (path / 'daily_coverage.json').write_text(json.dumps(coverage))
        for mode in ['base', 'trend', 'guard']:
            jobs.append((name, code, 0, mode))
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(run, jobs))
    for name, symbol, slip, mode in jobs:
        path = OUT / name
        base = json.loads((path / (symbol + '_base0/result.json')).read_text(encoding='utf8'))
        r = json.loads((path / (symbol + '_' + mode + '0/result.json')).read_text(encoding='utf8'))
        assert abs(r['final_equity'] / base['initial_equity'] - 1 - r['return']) < 1e-8
        print(base['start'], mode, r['return'], r['max_drawdown'], base['hold_return'])


def summarize():
    rows = []
    for name in ['local', 'recent']:
        for code in CODES + CHECK:
            for slip in ([0, 1] if name == 'recent' else [0]):
                row = dict(period=name, code=code, check=code in CHECK, slip=slip)
                for mode in ['base', 'trend', 'dayt', 'guard']:
                    path = OUT / name / (code + '_' + mode + str(slip))
                    data = json.loads((path / 'result.json').read_text(encoding='utf8'))
                    if mode == 'base':
                        row['hold'] = data['hold_return'] * 100
                        row['hold_dd'] = data['hold_max_drawdown'] * 100
                        initial = data['initial_equity']
                    row[mode] = data['return'] * 100
                    row[mode + '_dd'] = data['max_drawdown'] * 100
                    row[mode + '_fills'] = data['fills']
                    row[mode + '_shares'] = (sum(p['volume'] for p in data['positions'])
                                              if mode == 'base' else data['shares'])
                    assert abs(data['final_equity'] - initial * (1 + data['return'])) < .001
                rows.append(row)
    table = pd.DataFrame(rows)
    table.to_csv(OUT / 'summary.csv', index=False, float_format='%.5f')
    print(table[['period','code','slip','hold','base','trend','dayt','guard','guard_dd','guard_shares']].round(2).to_string(index=False))


if __name__ == '__main__':
    task = sys.argv[1]
    if task == 'prepare':
        prepare()
    elif task == 'summary':
        summarize()
    elif task == 'offsets':
        offsets()
    elif task in ('base', 'test'):
        jobs = [(n, c, s, m) for n in ['recent', 'local'] for c in CODES + CHECK
                for s in ([0, 1] if n == 'recent' else [0])
                for m in (['base'] if task == 'base' else ['trend', 'dayt', 'guard'])]
        with ProcessPoolExecutor(3) as pool:
            list(pool.map(run, jobs))
    else:
        raise SystemExit('expected prepare, base, test, summary or offsets')
