"""Paired cash and fill audit. See DayT_v0713_RestoreLots.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_exposure_gap import HISTORY, STARTS, OUT as PRIOR, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0713_RestoreLots import RestoreLots

OUT = cost.ROOT / 'restore_lots'


class Audit(RestoreLots):
    def __init__(self, enforce):
        super().__init__()
        self.enforce = enforce
        self.events = []
        self.current = None
        self.first_gap = None

    def close(self, close, prior_peak, was_full, invested, peak):
        if was_full and not invested and self.current is not None:
            self.current['status'] = 'expired'
            self.current = None
        return super().close(close, prior_peak, was_full, invested, peak)

    def orders(self, i, planned, shares, cash, quote):
        if self.invested and self.inventory and shares[0] == 0:
            self.index = i
            if self.first_gap is None and planned[0] < self.inventory:
                self.first_gap = i
            if self.current is None:
                need = self.inventory * np.round(quote * 1.003, 2) * 1.00026 + 5.
                self.current = dict(index=i, old=self.inventory, capacity=int(planned[0]),
                                    gap=max(0., need-cash[0]), status='open')
                assert (self.current['gap'] > 0) == (planned[0] < self.inventory)
                self.events.append(self.current)
        original = planned[0]
        super().orders(i, planned, shares, cash, quote)
        if not self.enforce:
            planned[0] = original
        return planned

    def buy(self, price):
        if self.current is not None:
            self.current.update(status='filled', delay=self.index-self.current['index'])
            self.current = None
        super().buy(price)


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
            events = []
            for name in ('active', 'wait'):
                policy = Audit(name == 'wait')
                result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                                 trace=True, strict_volume=True, slip=slip,
                                                 guard=policy, timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - result.end.iat[0]) < 1e-6
                row[name] = result.net.iat[0]
                row[name+'_dd'] = result.dd.iat[0]
                if name == 'active':
                    base = curve
                    row['first_gap'] = policy.first_gap
                else:
                    assert policy.first_gap == row['first_gap']
                for event in policy.events:
                    i = event['index']
                    qty = trades.loc[trades.day == days[i], 'quantity'].sum()
                    event.update(key, rule=name, day=days[i], filled=int(qty))
                    event['capacity_shares'] = int(min(b['volume'][i,4:6]) // 100) * 100
                    event['price_ok'] = (abs(b['open'][i,5] / b['previous'][i]-1) < .095 and
                                         np.round(b['open'][i,5]+.01*slip,2) <= np.round(b['close'][i,4]*1.003,2))
                    events.append(event)
                if group == 'extended' and not slip:
                    trades.to_csv(OUT/(name+'.csv'), index=False)
            if row['first_gap'] is None:
                np.testing.assert_array_equal(base, curve)
            else:
                k = (row['first_gap']-start)*240
                np.testing.assert_array_equal(base[:k+6], curve[:k+6])
                if k+4800 < len(curve):
                    row['delta20'] = (curve[k+4800]-base[k+4800])/base[0]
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
    data['gain'] = data.wait - data.active
    data['risk'] = data.wait_dd - data.active_dd
    data.to_csv(OUT/'accounts.csv')
    pd.DataFrame([event for _, events in rows for event in events]).to_csv(OUT/'events.csv', index=False)
    groups = data.groupby(['start','slip'])
    means = groups[['active','wait','gain','risk']].mean()
    means['trimmed'] = groups.gain.apply(lambda s: s.sort_values().iloc[:-3].mean())
    print((100*means).round(4).to_string())


if __name__ == '__main__':
    main()
