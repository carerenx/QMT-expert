"""Offline paired replay. See DayT_v0699_SecondBuy.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_reentry_loss import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0699_SecondBuy import SecondBuy

OUT = cost.ROOT / 'second_buy'
RULES = {'both': {}, 'up': dict(mode='up'), 'dip': dict(mode='dip'), 'time': dict(mode='time'),
         'short': dict(wait=10), 'long': dict(wait=40),
         'deep': dict(kind='deep'), 'breakout': dict(kind='breakout')}


def compare(b, start, end, key):
    row = key.copy()
    events = []
    days = b['days']
    for name, settings in [('base', None), *RULES.items()]:
        if name not in ('base', 'both') and not events:
            for suffix in ('', '_dd', '_early'):
                row[name+suffix] = row['base'+suffix]
            continue
        policy = None if settings is None else SecondBuy(**settings)
        result, trades, curve = cost.run(b, cost.PARAMS, start=start, end=end, trace=True,
                                        strict_volume=True, guard=policy, timing=policy, slip=key['slip'])
        assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
        assert abs(result.end.iloc[0] - curve[-1]) < .0001
        row[name] = result.net.iloc[0]
        row[name+'_dd'] = result.dd.iloc[0]
        row[name+'_early'] = curve[-60*240-1]/curve[0]-1
        if name == 'both':
            for event in policy.events:
                detail = dict(event, **key)
                for col in ('signal', 'fill', 'release'):
                    if detail[col] is not None:
                        detail[col] = days[detail[col]]
                events.append(detail)
        if key['group'] == 'extended' and not key['slip']:
            trades.to_csv(OUT/(name+'.csv'), index=False)
    return row, events


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        assert end <= len(days) and (b['history'].index[59:] < b['days']).all()
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0,1):
            key = dict(group=group, code=code, start=first, slip=slip)
            rows.append(compare(local, start, end, key))
    return rows


class Isolate2024(SecondBuy):
    """Post-hoc attribution only, never a candidate trading rule."""
    def __init__(self, days, only):
        super().__init__(wait=40)
        self.days = days
        self.only = only

    def orders(self, i, planned, shares, cash, quote):
        if self.entry and self.days[i].startswith('2024') != self.only:
            self.entry = False
        return super().orders(i, planned, shares, cash, quote)


def sensitivity(b):
    """Post-hoc diagnostics of wait length, initial cash and recovery year."""
    for only in (True, False):
        rule = Isolate2024(b['days'], only)
        result, trades, _ = cost.run(b, cost.PARAMS, trace=True, strict_volume=True,
                                      guard=rule, timing=rule)
        print('2024 only' if only else 'skip 2024', result.end.iloc[0], result.dd.iloc[0])
    rows = []
    for pct in (95, 98, 100, 102, 105):
        for wait in ([0, *range(30, 51)] if pct == 100 else [0, 40]):
            rule = SecondBuy(wait=wait) if wait else None
            result, trades, _ = cost.run(b, cost.PARAMS, trace=True, strict_volume=True,
                                          cash_start=round(2141.58*pct/100, 2), guard=rule, timing=rule)
            shares = trades[trades.day < '20251010'].shares.iloc[-1]
            rows.append(dict(pct=pct, wait=wait, shares=shares, net=result.net.iloc[0],
                             end=result.end.iloc[0], dd=result.dd.iloc[0]))
    pd.DataFrame(rows).to_csv(OUT/'sensitivity.csv', index=False)


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [row for batch in workers.map(sample, jobs()) for row in batch]
    data = pd.DataFrame([r for r, _ in rows])
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    match = data.merge(prior, on=['group','start','code','slip'], validate='one_to_one')
    assert len(data) == len(match) == len(prior) == 1310
    for col in ('base','base_dd','base_early'):
        np.testing.assert_allclose(match[col+'_x'], match[col+'_y'], atol=1e-9, rtol=0)
    b = extend()
    sensitivity(b)
    for slip in (0,1):
        key = dict(group='extended', code='601869.SH', start=b['days'][0], slip=slip)
        rows.append(compare(b, 0, len(b['days']), key))
    data = pd.DataFrame([r for r, _ in rows])
    data.to_csv(OUT/'accounts.csv', index=False)
    pd.DataFrame([e for _, events in rows for e in events]).to_csv(OUT/'events.csv', index=False)
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means[['base','base_dd','both','both_dd',*list(RULES)[1:]]]).round(3).to_string())


if __name__ == '__main__':
    main()
