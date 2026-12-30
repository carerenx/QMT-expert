"""Frozen development experiment. See DayT_v0716_AccountResearch.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_exposure_gap import HISTORY, STARTS, OUT as PRIOR, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0716_TrendAllocation import targets as trend
from Stragety.MiniQMT_Stragety.DayT.DayT_v0717_VolBreakout import targets as breakout
from Stragety.MiniQMT_Stragety.DayT.DayT_v0718_VolBudget import targets as budget

OUT = cost.ROOT / 'account_rebuild'
RULES = {'v0652': None, 'v0716': trend, 'v0717': breakout, 'v0718': budget}


class Allocation:
    def __init__(self, weights, start):
        self.weights = weights
        self.start = start

    def orders(self, i, planned, shares, cash, quote):
        w = self.weights[i-self.start]
        if np.isnan(w):
            planned[0] = 0
        elif w < 1:
            value = cash[0] + shares[0]*quote
            desired = int(value*w/(quote*100))*100
            planned[0] = min(planned[0], desired-shares[0])
        return planned


def replay(job):
    group, code, folder = job
    b = extend() if group == 'extended' else load_sample(group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    assert b['history'].index.min() >= '20200101'
    full = np.full(len(days), 2)
    rows = []
    for first in STARTS if group == 'history' else [days[0]]:
        start = days.index(first)
        end = start + 480 if group == 'history' else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for name, targets in RULES.items():
            allocation = None
            if targets:
                weights = targets(b['history'].iloc[:59+end], start)
                assert len(weights) == end-start
                allocation = Allocation(weights, start)
            for slip, scale in [(1,1), (3,2)]:
                r, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                             trace=True, strict_volume=True, slip=slip, fee_scale=scale,
                                             instructions=full if targets else None, timing=allocation)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1]-r.end.iat[0]) < 1e-6 and np.isfinite(curve).all()
                net = r.net.iat[0]
                rows.append(dict(group=group, code=code, start=first, version=name, slip=slip,
                                 net=net, annual=(1+net)**(242/(end-start))-1, dd=r.dd.iat[0],
                                 trades=len(trades), fees=r.fees.iat[0], end=r.end.iat[0]))
    return rows


def assess(data):
    keys = ['code','start','slip']
    metrics = ['annual','dd','net']
    baseline = data[data.version == 'v0652'][keys+metrics]
    paired = data.merge(baseline, on=keys, suffixes=('', '_base'), validate='many_to_one')
    assert len(paired) == len(data) == len(baseline)*4
    paired['gain'] = paired.annual - paired.annual_base
    paired['risk'] = paired.dd - paired.dd_base
    table = []
    for (version, slip), g in paired.groupby(['version','slip']):
        assert not g.duplicated('code start'.split()).any()
        stocks = g.groupby('code')[metrics+['gain','risk','trades']].mean()
        row = stocks.mean().to_dict()
        row.update(version=version, slip=slip, trimmed=stocks.gain.sort_values().iloc[:-3].mean(),
                   worst=g.groupby('start').gain.mean().min())
        for level in (25,35,40):
            row['within'+str(level)] = (g.dd <= level/100).groupby(g.code).mean().mean()
        risk_ok = row['dd'] <= .40 and row['risk'] <= .02
        primary = row['gain'] >= .05 and row['worst'] > 0 and row['trimmed'] > 0
        row['passed'] = risk_ok and (primary if slip == 1 else row['gain'] > 0)
        table.append(row)
    return pd.DataFrame(table), paired


def main():
    OUT.mkdir(exist_ok=True)
    audit = pd.read_csv(HISTORY/'audit.csv')
    tasks = [('history', code, HISTORY) for code in audit.loc[audit.status == 'valid','code']]
    tasks.extend(j for j in jobs() if j[0] == 'recent')
    tasks.append(('extended','601869.SH',None))
    assert len(tasks) == len({j[1] for j in tasks}) == 506
    with ProcessPoolExecutor(max_workers=8) as pool:
        data = pd.DataFrame([row for batch in pool.map(replay, tasks) for row in batch])
    keys = ['group','code','start']
    old = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str}).query('slip == 1').set_index(keys).sort_index()
    base = data.query("version == 'v0652' and slip == 1").set_index(keys).sort_index()
    assert len(base) == 789 and base.index.equals(old.index)
    np.testing.assert_allclose(base[['net','dd']], old[['active','active_dd']], atol=1e-9, rtol=0)
    summary, paired = assess(data[data.group != 'extended'])
    data.to_csv(OUT/'accounts.csv', index=False)
    summary.to_csv(OUT/'summary.csv', index=False)
    paired.groupby(['version','slip','start'])[['annual','dd','gain','risk','net']].mean().to_csv(OUT/'groups.csv')
    print(summary.round(5).to_string(index=False))
    print('Eligible', summary.groupby('version').passed.all().to_dict())


if __name__ == '__main__':
    main()
