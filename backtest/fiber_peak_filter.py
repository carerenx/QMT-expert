"""Offline paired minute study. See DayT_v0709_PeakFilter.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_peak_budget import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0709_PeakFilter import PeakFilter, filters

OUT = cost.ROOT / 'peak_filter'


def replay(job):
    group, code, folder = job
    historical = group.startswith('pool')
    if group == 'extended':
        b = extend()
    else:
        b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    assert b['history'].index.min() >= '20200101'
    assert np.isfinite(b['volume']).all() and (b['volume'] >= 0).all()
    masks = filters(b['history'], b['volume'])
    # Post-hoc neighbourhood checks. Same decision and order logic.
    for length, lag in [(15, 5), (25, 5), (20, 3), (20, 10)]:
        ma = b['history'].rolling(length).mean()
        masks[f'ma{length}_{lag}'] = (ma < ma.shift(lag)).to_numpy()[59:]
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start + 480 if historical else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0, 1):
            row = dict(group=group, code=code, start=first, slip=slip)
            for name, mask in [('half', np.ones(len(days), dtype=bool)), *masks.items()]:
                # Until the unfiltered first plan, all accounts are identical.
                if name != 'half' and 'first_plan' not in row:
                    for suffix in ('', '_dd', '_early'):
                        row[name+suffix] = row['half'+suffix]
                    continue
                policy = PeakFilter(mask)
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=policy, timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iloc[0]) < .0001
                row[name] = result.net.iloc[0]
                row[name+'_dd'] = result.dd.iloc[0]
                row[name+'_early'] = curve[-60*240-1]/curve[0]-1
                if code == '600633.SH' and first == '20230103' and name == 'trend':
                    trades.to_csv(OUT/f'{code}_{slip}.csv', index=False)
                if name == 'half' and policy.decisions:
                    i = policy.decisions[0]
                    row['first_plan'] = days[i]
                    row['warm'] = i >= 25
                    row['first_fill'] = -trades.loc[trades.day == days[i], 'quantity'].sum()
                    for rule, allowed in masks.items():
                        row[rule+'_pass'] = bool(allowed[i])
                    if not slip and group == 'extended':
                        print('Long account plans', [(days[j], bool(masks['volume'][j]),
                                                      bool(masks['trend'][j])) for j in policy.decisions])
            rows.append(row)
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    tasks = [*jobs(), ('extended', '601869.SH', None)]
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.DataFrame([r for batch in workers.map(replay, tasks) for r in batch])
    keys = ['group','start','code','slip']
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    data = data.set_index(keys).sort_index()
    prior = prior.set_index(keys).sort_index()
    assert len(data) == 1312 and data.index.is_unique and data.index.equals(prior.index)
    for suffix in ('', '_dd', '_early'):
        col = 'half' + suffix
        np.testing.assert_allclose(data[col], prior[col], atol=1e-9, rtol=0)
    for col in ('base', 'base_dd', 'base_early', 'reason', 'release'):
        data[col] = prior[col]
    assert data.loc[data.first_plan.notna(), 'warm'].all()
    data.to_csv(OUT/'accounts.csv')
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    print((100*means[['base','base_dd','half','volume','trend','both','both_dd']]).round(3).to_string())


if __name__ == '__main__':
    main()
