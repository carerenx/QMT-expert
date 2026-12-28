"""Matched accounts and first filled trim per path. See DayT_v0707_PeakBudget.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_peak_trim import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample, PeakTrim
from Stragety.MiniQMT_Stragety.DayT.DayT_v0707_PeakBudget import PeakBudget

OUT = cost.ROOT / 'peak_budget'


class Observe(PeakTrim):
    """Log the first completed reduction before a breakout or full exit."""
    def __init__(self):
        super().__init__()
        self.initial = None
        self.event = None

    def orders(self, i, planned, shares, cash, quote):
        if self.initial is not None and self.cap is None and self.event is None:
            sold = self.initial - shares[0]
            if sold > 0:
                self.event = dict(index=i, reason='exit' if planned[0] < 0 else 'break',
                                  sold=sold, capacity=planned[0], before=shares[0])
            self.initial = None
        if self.cap is None and self.ready and shares[0] >= 200:
            self.initial = shares[0]
        return super().orders(i, planned, shares, cash, quote)


def audit(row, policy, trades, b, start, end, base, curve):
    event = policy.event
    if not event:
        return
    j = event['index']
    day = b['days'][j]
    row.update(event, release=day)
    if event['reason'] != 'break':
        return
    filled = trades.loc[trades.day == day, 'quantity'].sum()
    row['short'] = max(0, event['sold'] - event['capacity'])
    row['missing'] = max(0, event['sold'] - filled)
    k = 240 * (j - start + 1)
    row['gap'] = (curve[k] - base[k]) / base[0]
    if j + 20 < end:
        t = k + 20 * 240
        row['change20'] = (curve[t] - base[t]) / base[0] - row['gap']
        # Fixed missing shares vs cash, marked at the release close. No hypothetical fills.
        move = b['close'][j+20,-1] - b['close'][j,-1] + b['div'][j+1:j+21].sum()
        row['exposure20'] = -row['missing'] * move / base[0]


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
            for name in ('base', 'half', 'budget', 'extra'):
                policy = None
                if name == 'half':
                    policy = Observe()
                elif name != 'base':
                    policy = PeakBudget(b['previous'], .05 if name == 'extra' else 0.)
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=policy, timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iloc[0]) < .0001
                row[name] = result.net.iloc[0]
                row[name+'_dd'] = result.dd.iloc[0]
                row[name+'_early'] = curve[-60*240-1]/curve[0]-1
                if name == 'base':
                    baseline = curve
                elif name == 'half':
                    audit(row, policy, trades, local, start, end, baseline, curve)
                if not slip and (group == 'extended' or (group == 'recent' and code == '600105.SH')):
                    trades.to_csv(OUT/f'{code}_{name}.csv', index=False)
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
    for name in ('base', 'half'):
        for suffix in ('', '_dd', '_early'):
            col = name + suffix
            np.testing.assert_allclose(data[col], prior[col], atol=1e-9, rtol=0)
    data.to_csv(OUT/'accounts.csv')
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    print((100*means[['base','base_dd','half','budget','budget_dd','extra']]).round(3).to_string())


if __name__ == '__main__':
    main()
