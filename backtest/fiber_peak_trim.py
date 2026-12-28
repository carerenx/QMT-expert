"""Offline matched replay. See DayT_v0706_PeakTrim.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_peak_age import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0706_PeakTrim import PeakTrim

OUT = cost.ROOT / 'peak_trim'
MODES = ('half', 'ceil', 'one')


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
            for name in ('base', *MODES):
                policy = None if name == 'base' else PeakTrim(name)
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=policy, timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iloc[0]) < .0001
                row[name] = result.net.iloc[0]
                row[name+'_dd'] = result.dd.iloc[0]
                row[name+'_early'] = curve[-60*240-1]/curve[0]-1
                if not slip and (group == 'extended' or code in ('601222.SH', '600415.SH')):
                    trades.to_csv(OUT/f'{group}_{code}_{first}_{name}.csv', index=False)
            rows.append(row)
    return rows


def cash_audit():
    """Post-hoc sensitivity to whole-lot sizing on the extended account."""
    b = extend()
    rows = []
    for delta in range(-200, 201, 10):
        row = dict(cash=round(2141.58 + delta, 2))
        for name in ('base', 'half'):
            policy = PeakTrim() if name == 'half' else None
            result, trades, _ = cost.run(b, cost.PARAMS, trace=True, strict_volume=True,
                                         guard=policy, timing=policy, cash_start=row['cash'])
            row[name] = result.end.iloc[0]
            row[name+'_before_exit'] = 200 + trades.loc[trades.day < '20251010', 'quantity'].sum()
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT/'cash.csv', index=False)


def main():
    OUT.mkdir(exist_ok=True)
    tasks = [*jobs(), ('extended', '601869.SH', None)]
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.DataFrame([r for batch in workers.map(replay, tasks) for r in batch])
    keys = ['group','start','code','slip']
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    match = data.merge(prior[keys + ['base','base_dd','base_early','age10','age10_dd','age10_count']],
                       on=keys, validate='one_to_one', suffixes=('', '_prior'))
    assert len(data) == len(match) == len(prior) == 1312
    for col in ('base','base_dd','base_early'):
        np.testing.assert_allclose(match[col], match.pop(col+'_prior'), atol=1e-9, rtol=0)
    quiet = match[match.age10_count == 0]
    for mode in MODES:
        for suffix in ('', '_dd', '_early'):
            np.testing.assert_array_equal(quiet[mode+suffix], quiet['base'+suffix])
    match.to_csv(OUT/'accounts.csv', index=False)
    cash_audit()
    means = match.groupby(['slip','group','start']).mean(numeric_only=True)
    print((100*means[['base','base_dd','age10', 'half','half_dd','ceil','one']]).round(3).to_string())


if __name__ == '__main__':
    main()
