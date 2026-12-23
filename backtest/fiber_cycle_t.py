"""Offline paired replay. See DayT_v0696_CycleT.md."""
from concurrent.futures import ProcessPoolExecutor
from zipfile import ZipFile

import numpy as np
import pandas as pd

from backtest.fiber_history import LOCAL
from backtest.fiber_start_trend import WINDOWS, cost, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0696_CycleT import reversal, session

OUT = cost.ROOT/'cycle_t'
MODES = ['base', 'protected', 'extra', 'core', 'minutes', 'symmetric']


def daily_bars(job, b):
    group, code, folder = job
    fields = ['open','high','low','close','volume']
    if group == 'fiber':
        raw = pd.read_pickle(cost.ROOT/'baseline/candidate_daily_raw.pkl')[code]
    elif group == 'recent':
        raw = pd.read_pickle(folder/(code+'.pkl'))[1]
    else:
        with ZipFile(LOCAL.parents[1]/'股票日线/股票全量数据.zip') as archive:
            path = next(n for n in archive.namelist() if n.endswith(code+'.csv'))
            raw = pd.read_csv(archive.open(path), dtype={'交易日':str}).set_index('交易日')
        raw = raw[['开盘价','最高价','最低价','收盘价','成交量（手）']]
        raw.columns = fields
    h = b['history']
    dates = h.index.append(pd.Index([b['days'][-1]]))
    raw = raw.loc[dates, fields].astype(float)
    assert raw.index.equals(dates) and raw.index.is_unique and dates.min() >= '20200101'
    assert (raw > 0).all().all() and np.isfinite(raw).all().all(), code
    assert raw.close.between(raw.low, raw.high).all() and raw.open.between(raw.low, raw.high).all(), code
    np.testing.assert_allclose(raw.close.iloc[60:], b['close'][:,-1], atol=.011, rtol=0)
    prices = raw.iloc[:-1, :4].mul(h/raw.close.iloc[:-1], axis=0)
    return prices.to_numpy(), raw.volume.to_numpy()


def candidate(b, bars, i):
    # The shared signal configuration reads local account settings on import.
    from Stragety.MiniQMT_Stragety.core.signals import compute_signal

    prices, volume = bars
    window = prices[i:i+60]
    aligned = window*(b['previous'][i]/window[-1,3])
    signal = compute_signal(*aligned.T.tolist(), volume[i:i+60].tolist(),
                            today_open=b['open'][i,0], yesterday_close=b['previous'][i])
    return reversal(b['mark'][i], signal)


class Overlay:
    def __init__(self, mode, bars, hits):
        self.mode = mode
        self.bars = bars
        self.hits = hits
        self.legs = []

    def close(self, close, prior_peak, was_full, invested, peak):
        self.armed = peak > 0
        return invested, peak

    def buy(self, price):
        pass

    def session(self, b, i, cash, slip, settled):
        if settled < (200 if self.mode == 'core' else 300):
            return []
        if self.armed and self.mode not in ('core', 'extra'):
            return []
        if i not in self.hits:
            self.hits[i] = candidate(b, self.bars, i)
        hit = self.hits[i]
        if hit is None:
            return []
        exit_rule = self.mode if self.mode in ('minutes', 'symmetric') else 'atr'
        legs = session(b, i, cash, slip, hit, exit_rule)
        if legs:
            def contribution(orders):
                return sum(q*(b['close'][i,-1]-p)-fee for _, q, p, fee in orders)
            event = dict(day=b['days'][i], armed=self.armed, sold=legs[0][2],
                         bought=legs[1][2] if len(legs)==2 else None, pnl=contribution(legs),
                         fees=sum(t[3] for t in legs), sell_bar=legs[0][0], target=hit[1])
            if self.mode == 'protected':
                for rule in ['symmetric', 'minutes', 'late']:
                    alternate = session(b, i, cash, slip, hit, rule)
                    assert alternate[0] == legs[0]
                    event[rule] = contribution(alternate)
                    event[rule+'_closed'] = len(alternate) == 2
            self.legs.append(event)
        return legs


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    bars = daily_bars(job, b)
    days = list(b['days'])
    assert (b['history'].index[59:] < np.asarray(days)).all()
    rows = []
    legs = []
    hits = {}
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0, 1):
            key = dict(group=group, code=code, start=first, slip=slip)
            row = key.copy()
            for mode in MODES:
                policy = None if mode == 'base' else Overlay(mode, bars, hits)
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end, trace=True,
                    strict_volume=True, guard=policy, intraday=policy.session if policy else None, slip=slip)
                r = result.iloc[0]
                assert abs(curve[-1]-r.end) < 1e-5
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                row[mode] = r.net
                row[mode+'_dd'] = r.dd
                if policy:
                    if not policy.legs:
                        assert abs(r.net-row['base']) < 1e-9
                    row[mode+'_direct'] = sum(t['pnl'] for t in policy.legs)/curve[0]
                    legs.extend(dict(**key, mode=mode, **t) for t in policy.legs)
                if group == 'fiber':
                    trades.to_csv(OUT/f'{mode}_{slip}.csv', index=False)
            rows.append(row)
    return rows, legs


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = list(workers.map(sample, jobs()))
    data = pd.DataFrame([r for rows, _ in batches for r in rows])
    legs = pd.DataFrame([t for _, events in batches for t in events])
    prior = pd.read_csv(cost.ROOT/'start_trend'/'accounts.csv', dtype={'start':str}).query("account=='fixed'")
    check = data.merge(prior, on=['group','code','start','slip'], validate='one_to_one')
    assert len(check) == len(data) == len(prior) == 1310
    for col in ['base','base_dd']:
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    data.to_csv(OUT/'accounts.csv', index=False)
    legs.to_csv(OUT/'legs.csv', index=False)
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means[MODES]).round(3).to_string())
