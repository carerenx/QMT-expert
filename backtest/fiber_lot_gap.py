"""Offline account replay. See DayT_v0700_LotGap.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_reentry_loss import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0700_LotGap import LotGap

OUT = cost.ROOT / 'lot_gap'
RULES = {'main': (.08,20), 'tight': (.05,20), 'wide': (.10,20), 'short': (.08,10), 'long': (.08,40)}


def compare(b, start, end, key):
    row = key.copy()
    cash = round(2141.58 * key['pct'] / 100, 2)
    events = []
    for name, (threshold, wait) in [('base', (-1, 20)), *RULES.items()]:
        if key['pct'] != 100 and name not in ('base', 'main', 'long'):
            continue
        policy = LotGap(threshold, wait)
        # Up to the first eligible order the two accounts are identical.
        if name != 'base' and minimum > threshold:
            for suffix in ('', '_dd', '_early', '_shares'):
                row[name+suffix] = row['base'+suffix]
            continue
        result, trades, curve = cost.run(b, cost.PARAMS, start=start, end=end, trace=True,
                                        strict_volume=True, cash_start=cash, slip=key['slip'],
                                        guard=policy, timing=policy)
        if name == 'base':
            minimum = policy.minimum
            baseline = trades.set_index('day').shares.reindex(b['days'][start:end]).ffill().fillna(200)
        assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
        assert abs(result.end.iloc[0] - curve[-1]) < .0001
        row[name] = result.net.iloc[0]
        row[name+'_dd'] = result.dd.iloc[0]
        row[name+'_early'] = curve[-60*240-1]/curve[0]-1
        row[name+'_shares'] = result.shares.iloc[0]
        if policy.active and result.shares.iloc[0] >= policy.active['target']:
            policy.active.update(reason='filled', reached=True)
        for event in policy.events:
            detail = dict(event, mode=name, **key)
            detail['day'] = b['days'][detail['day']]
            if detail['reached']:
                hit = trades[(trades.day >= detail['day']) & (trades.shares >= detail['target'])].iloc[0]
                detail['hit'] = hit.day
                detail['extra'] = hit.shares - baseline.loc[hit.day]
            events.append(detail)
        if key['group'] == 'extended' and key['pct'] == 100 and not key['slip']:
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
        for pct in [95, 98, 100, 102, 105]:
            for slip in ([0,1] if pct == 100 else [0]):
                key = dict(group=group, code=code, start=first, slip=slip, pct=pct)
                rows.append(compare(local, start, end, key))
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [row for batch in workers.map(sample, jobs()) for row in batch]
    data = pd.DataFrame([r for r, _ in rows]).query('pct == 100')
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    match = data.merge(prior, on=['group','start','code','slip'], validate='one_to_one')
    assert len(data) == len(match) == len(prior) == 1310
    for col in ('base','base_dd','base_early'):
        np.testing.assert_allclose(match[col+'_x'], match[col+'_y'], atol=1e-9, rtol=0)
    b = extend()
    for pct in [95, 98, 100, 102, 105]:
        for slip in ([0,1] if pct == 100 else [0]):
            key = dict(group='extended', code='601869.SH', start=b['days'][0], slip=slip, pct=pct)
            rows.append(compare(b, 0, len(b['days']), key))
    data = pd.DataFrame([r for r, _ in rows])
    data.to_csv(OUT/'accounts.csv', index=False)
    pd.DataFrame([e for _, events in rows for e in events]).to_csv(OUT/'events.csv', index=False)
    means = data.groupby(['pct','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means.loc[100, ['base','base_dd','main','main_dd','tight','wide','short','long']]).round(3).to_string())


if __name__ == '__main__':
    main()
