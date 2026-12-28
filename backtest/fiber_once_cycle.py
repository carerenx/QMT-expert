"""Offline control after the v0707 attribution. See DayT_v0708_OncePerCycle.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_peak_budget import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample, PeakTrim
from Stragety.MiniQMT_Stragety.DayT.DayT_v0708_OncePerCycle import OncePerCycle

OUT = cost.ROOT / 'once_cycle'


def replay(job):
    group, code, folder = job
    historical = group.startswith('pool')
    if group == 'extended':
        b = extend()
    else:
        b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start + 480 if historical else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0, 1):
            row = dict(group=group, code=code, start=first, slip=slip)
            for name in ('half', 'once'):
                policy = PeakTrim() if name == 'half' else OncePerCycle()
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=policy, timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iloc[0]) < .0001
                row[name] = result.net.iloc[0]
                row[name+'_dd'] = result.dd.iloc[0]
                row[name+'_early'] = curve[-60*240-1]/curve[0]-1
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
    for name in ('half',):
        for suffix in ('', '_dd', '_early'):
            col = name + suffix
            np.testing.assert_allclose(data[col], prior[col], atol=1e-9, rtol=0)
    data['base'] = prior.base
    data['base_dd'] = prior.base_dd
    data['base_early'] = prior.base_early
    data.to_csv(OUT/'accounts.csv')
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    print((100*means[['base','base_dd','half','once','once_dd']]).round(3).to_string())


if __name__ == '__main__':
    main()
