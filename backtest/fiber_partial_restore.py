"""Offline matched study. See DayT_v0714_PartialRestore.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_restore_lots import OUT as PRIOR, HISTORY, STARTS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0714_PartialRestore import PartialRestore

OUT = cost.ROOT / 'partial_restore'


class Audit(PartialRestore):
    def __init__(self):
        super().__init__()
        self.events = []
        self.first_gap = None
        self.day = None

    def close(self, close, prior_peak, was_full, invested, peak):
        if was_full and not invested and self.events and 'last' not in self.events[-1]:
            self.events[-1]['last'] = self.day
            if self.cap is not None:
                self.events[-1]['status'] = 'expired'
        return super().close(close, prior_peak, was_full, invested, peak)

    def orders(self, i, planned, shares, cash, quote):
        self.day = i
        budget = int(planned[0])
        cap = self.cap
        if self.first_gap is None and self.invested and not shares[0] and budget < self.inventory:
            self.first_gap = i
        super().orders(i, planned, shares, cash, quote)
        if cap is None and self.cap is not None:
            self.events.append(dict(index=i, old=self.inventory, budget=budget, cap=self.cap, status='open'))
        if cap is not None and self.cap is None:
            self.events[-1].update(status='released', delay=i-self.events[-1]['index'])
        return planned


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
        for slip in (0, 1):
            key = dict(group=group, code=code, start=first, slip=slip)
            row = key.copy()
            policy = Audit()
            for name, rule in [('active', None), ('partial', policy)]:
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=rule, timing=rule)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iat[0]) < 1e-6
                row[name] = result.net.iat[0]
                row[name+'_dd'] = result.dd.iat[0]
                if name == 'active':
                    base = curve
                if group == 'extended' and not slip:
                    trades.to_csv(OUT/(name+'.csv'), index=False)
            row['first_gap'] = policy.first_gap
            if policy.first_gap is None:
                np.testing.assert_array_equal(base, curve)
            else:
                k = (policy.first_gap-start)*240
                np.testing.assert_array_equal(base[:k+6], curve[:k+6])
                if k+4800 < len(curve):
                    row['delta20'] = (curve[k+4800]-base[k+4800])/base[0]
            for event in policy.events:
                day = days[event['index']]
                last = days[event.get('last', end-1)]
                buys = trades.loc[trades.day.between(day, last) & trades.quantity.gt(0)]
                event['restored'] = bool(buys.shares.ge(event['old']).any())
                event['entered'] = not buys.empty
                event.update(key, day=day, filled=int(trades.loc[trades.day == day,'quantity'].sum()))
            rows.append((row, policy.events))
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
    for col in ('active','active_dd','first_gap'):
        np.testing.assert_allclose(data[col], prior[col], atol=1e-9, rtol=0)
    data['wait'] = prior.wait
    data['gain'] = data.partial - data.active
    data['risk'] = data.partial_dd - data.active_dd
    data.to_csv(OUT/'accounts.csv')
    pd.DataFrame([event for _, events in rows for event in events]).to_csv(OUT/'events.csv', index=False)
    groups = data.groupby(['start','slip'])
    means = groups[['active','wait','partial','gain','risk']].mean()
    means['trimmed'] = groups.gain.apply(lambda s: s.sort_values().iloc[:-3].mean())
    print((100*means).round(4).to_string())


if __name__ == '__main__':
    main()
