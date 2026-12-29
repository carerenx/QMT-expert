"""Paired minute replay. See DayT_v0712_ConfirmExit.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_exposure_gap import HISTORY, STARTS, OUT as PRIOR, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0712_ConfirmExit import ConfirmExit

OUT = cost.ROOT / 'confirm_exit'


class Audit(ConfirmExit):
    def __init__(self):
        super().__init__()
        self.events = []

    def close(self, close, prior_peak, was_full, invested, peak):
        if self.waiting:
            self.events[-1]['outcome'] = 'recovered' if invested else 'confirmed'
        return super().close(close, prior_peak, was_full, invested, peak)

    def orders(self, i, planned, shares, cash, quote):
        if self.waiting:
            self.events.append(dict(index=i, shares=shares[0], outcome='pending'))
        return super().orders(i, planned, shares, cash, quote)


def replay(job):
    group, code, folder = job
    b = extend() if group == 'extended' else load_sample(group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    rows = []
    for first in STARTS if group == 'history' else [days[0]]:
        start = days.index(first)
        end = start + 480 if group == 'history' else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0,1):
            key = dict(group=group, code=code, start=first, slip=slip)
            row = key.copy()
            policy = Audit()
            for name, rule in [('active', None), ('confirm', policy)]:
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=rule, timing=rule)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iat[0]) < 1e-6
                row[name] = result.net.iat[0]
                row[name+'_dd'] = result.dd.iat[0]
                row[name+'_early'] = curve[-60*240-1]/curve[0]-1
                if name == 'active':
                    base = curve
                if group == 'extended' and not slip:
                    trades.to_csv(OUT/(name+'.csv'), index=False)
            events = policy.events
            if not events:
                np.testing.assert_array_equal(base, curve)
            else:
                first_i = events[0]['index']
                k = (first_i - start)*240
                np.testing.assert_array_equal(base[:k+6], curve[:k+6])
                row['first'] = events[0]['outcome']
                if first_i + 20 <= end:
                    row['delta20'] = (curve[k+4800]-base[k+4800])/base[0]
            for event in events:
                i = event['index']
                event.update(key, day=days[i], signal=b['history'].index[59+i])
            rows.append((row, events))
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    audit = pd.read_csv(HISTORY/'audit.csv')
    tasks = [('history', code, HISTORY) for code in audit.loc[audit.status == 'valid','code']]
    tasks.extend(j for j in jobs() if j[0] == 'recent')
    tasks.append(('extended','601869.SH',None))
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = [row for batch in pool.map(replay, tasks) for row in batch]
    keys = ['group','code','start','slip']
    data = pd.DataFrame([row for row, _ in rows]).set_index(keys).sort_index()
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str}).set_index(keys).sort_index()
    assert len(data) == 1578 and data.index.is_unique and data.index.equals(prior.index)
    for col in ('active','active_dd'):
        np.testing.assert_allclose(data[col], prior[col], atol=1e-9, rtol=0)
    data['gain'] = data.confirm - data.active
    data['risk'] = data.confirm_dd - data.active_dd
    data['early'] = data.confirm_early - data.active_early
    data.to_csv(OUT/'accounts.csv')
    pd.DataFrame([event for _, events in rows for event in events]).to_csv(OUT/'events.csv', index=False)
    groups = data.groupby(['start','slip'])
    means = groups[['active','confirm','gain','risk','early']].mean()
    means['trimmed'] = groups.gain.apply(lambda s: s.sort_values().iloc[:-3].mean())
    print((100*means).round(4).to_string())


if __name__ == '__main__':
    main()
