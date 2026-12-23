"""Offline study. See DayT_v0693_RecoveryAge.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_start_trend import WINDOWS, cost, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0693_RecoveryAge import RecoveryAge

OUT = cost.ROOT/'recovery_age'
RULES = {'base': (20, None), 'age60': (60, 'both'), 'age20': (20, 'both'),
         'age120': (120, 'both'), 'deep': (60, 'deep'), 'breakout': (60, 'breakout'),
         'release60': (60, 'both'), 'release20': (20, 'both')}


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    rows = []
    cycles = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        matched = round(2141.58*b['open'][start, 0]/32.08, 2)
        assert (b['history'].index[59:] < np.asarray(days)).all()
        for account, cash in [('fixed', 2141.58), ('matched', matched)]:
            for slip in (0, 1):
                key = dict(group=group, code=code, start=first, account=account, slip=slip)
                row = key.copy()
                for mode, (wait, reason) in RULES.items():
                    # A later threshold cannot fire before the first eligible 20-day signal.
                    if mode != 'base' and not possible:
                        row[mode] = row['base']
                        row[mode+'_dd'] = row['base_dd']
                        if mode == 'age60':
                            row['age60_early'] = row['base_early']
                        continue
                    policy = RecoveryAge(wait, reason, mode.startswith('release'))
                    result, trades, curve = cost.run(
                        local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                        guard=policy, timing=policy, slip=slip, cash_start=cash)
                    r = result.iloc[0]
                    assert abs(curve[-1]-r.end) < 1e-5
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    row[mode] = r.net
                    row[mode+'_dd'] = r.dd
                    if mode in ('base', 'age60'):
                        row[mode+'_early'] = curve[-60*240-1]/curve[0]-1
                        row['early_end'] = days[end-61]
                    if mode == 'base':
                        possible = any(c['trigger'] is not None for c in policy.cycles)
                        if slip == 0:
                            for c in policy.cycles:
                                fill = c['fill']
                                if fill is None:
                                    continue
                                arm = c['arm']
                                cycles.append(dict(**key, reason=c['reason'], fill=days[fill],
                                    signal=days[c['signal']], observed=end-fill,
                                    arm_age=arm-fill if arm is not None else None))
                    if group == 'fiber' and account == 'fixed' and slip == 0:
                        trades.to_csv(OUT/f'{mode}.csv', index=False)
                rows.append(row)
    return rows, cycles


def attribute(cycles):
    fills = pd.read_csv(cost.ROOT/'lot_trend'/'fills.csv',
                        dtype={'start':str, 'day':str}).query("source=='recovery'")
    keys = ['group', 'code', 'start', 'account', 'slip']
    linked = pd.merge_asof(fills.assign(t=fills.day.astype(int)).sort_values('t'),
                           cycles.assign(t=cycles.fill.astype(int)).sort_values('t'), by=keys, on='t')
    assert linked.reason.notna().all() and (linked.fill <= linked.day).all()
    linked.drop(columns='t').to_csv(OUT/'batches.csv', index=False)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(cost.ROOT/'lot_trend'/'accounts.csv', dtype={'start':str})
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = list(workers.map(sample, jobs()))
    data = pd.DataFrame([row for rows, _ in batches for row in rows])
    cycles = pd.DataFrame([c for _, records in batches for c in records])
    keys = ['group','code','start','account','slip']
    check = data.merge(prior, on=keys, validate='one_to_one')
    assert len(check) == len(data) == len(prior) == 2620
    for col in ('base','base_dd'):
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    attribute(cycles)
    cycles.to_csv(OUT/'cycles.csv', index=False)
    data.to_csv(OUT/'accounts.csv', index=False)
    means = data.groupby(['account','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means.loc['fixed', 0]).round(2).to_string())
