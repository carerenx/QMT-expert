"""Offline paired replay. See DayT_v0704_EntryStrength.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_lot_gap import OUT as PRIOR, LotGap, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0704_EntryStrength import EntryStrength

OUT = cost.ROOT / 'entry_strength'
KEY = ['group', 'code', 'start', 'slip', 'pct']
MODES = ['either', 'trend', 'surge', 'both', 'reverse', 'low', 'high', 'either40']


def sample(args):
    job, rows = args
    group, code, folder = job
    b = extend() if group == 'extended' else load_sample(
        'history' if group.startswith('pool') else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    volume = b['volume'][:, :5].sum(axis=1)
    history = b['history'].to_numpy()
    records = []
    for row in rows:
        start = days.index(row['start'])
        end = start+480 if group.startswith('pool') else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for mode in ['main','long',*MODES]:
            if row['pct'] != 100 and mode not in ('main','long','either','either40'):
                continue
            gap = LotGap(wait=40 if mode in ('long','either40') else 20)
            rule = 'either' if mode == 'either40' else mode
            policy = EntryStrength(gap, history, volume, b['previous'], rule) if mode in MODES else gap
            result, trades, curve = cost.run(
                local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                cash_start=round(2141.58*row['pct']/100, 2), slip=row['slip'], guard=policy, timing=policy)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            values = [result.net.iloc[0], result.dd.iloc[0], curve[-60*240-1]/curve[0]-1]
            for suffix, value in zip(('', '_dd', '_early'), values):
                if mode not in MODES:
                    assert abs(row[mode+suffix] - value) < 1e-9
                row[mode+suffix] = value
            if (group == 'extended' or code in ('002115.SZ', '600355.SH')) and row['pct'] == 100 and not row['slip']:
                trades.to_csv(OUT/f"{code}_{row['start']}_{mode}.csv", index=False)
            if mode in ('either','either40'):
                for event in policy.decisions:
                    detail = {k:row[k] for k in KEY}
                    detail.update(event, mode=mode, day=days[event['day']])
                    records.append(detail)
    return rows, records


def audit(data, events, prior_events):
    # First eligible fill is shared by all paths. Freeze the first decision
    # for this diagnostic only, so a random account allocation has a known mean.
    cols = ['group','start']
    original = prior_events.query("mode == 'main' and pct == 100 and slip == 0")
    first = original.sort_values('day').drop_duplicates(KEY)
    chosen = events.query("mode == 'either' and pct == 100 and slip == 0")
    first = first.merge(chosen, on=KEY+['day'], validate='one_to_one')
    assert len(first) == len(original.drop_duplicates(KEY))
    paired = data[KEY+['base','main','either']].merge(first[KEY+['day','direct','ratio','up','trend','extra','reached']],
                        on=KEY, validate='one_to_one')
    paired['direct_gain'] = paired.base - paired.main
    paired['frozen_gain'] = paired.direct_gain * paired.direct
    paired['random_gain'] = paired.direct_gain * paired.groupby(cols).direct.transform('mean')
    paired['selection_gain'] = paired.frozen_gain - paired.random_gain
    paired.to_csv(OUT/'first.csv', index=False)


def main():
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    events = pd.read_csv(PRIOR/'events.csv', dtype={'start':str,'day':str})
    eligible = events[events['mode'].isin(['main','long'])][KEY].drop_duplicates()
    prior = prior.merge(eligible.assign(eligible=True), how='left', on=KEY, validate='one_to_one')
    assert len(prior) == 3936
    # Until the first eligible fill all variants have the same account and orders.
    skip = prior[prior.eligible.isna()].copy()
    for mode in MODES:
        for suffix in ('','_dd','_early'):
            col = ('long' if mode == 'either40' else 'main') + suffix
            np.testing.assert_allclose(skip[col], skip['base'+suffix], atol=1e-9, rtol=0)
            skip[mode+suffix] = skip[col].where((skip.pct == 100) | mode.startswith('either'))
    lookup = {(g,c):(g,c,f) for g,c,f in jobs()}
    lookup['extended','601869.SH'] = ('extended','601869.SH',None)
    tasks = [(lookup[key], group.to_dict('records')) for key,group in
             prior[prior.eligible.notna()].groupby(['group','code'])]
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = list(workers.map(sample, tasks))
    runs = pd.DataFrame([row for rows,_ in batches for row in rows])
    data = pd.concat([skip, runs], ignore_index=True)
    assert len(data) == len(prior) and not data.duplicated(KEY).any()
    data.to_csv(OUT/'accounts.csv', index=False)
    decisions = pd.DataFrame([e for _,batch in batches for e in batch])
    decisions.to_csv(OUT/'events.csv', index=False)
    audit(data, decisions, events)
    means = data.groupby(['pct','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means.loc[100, ['base','main','either_dd',*MODES]]).round(3).to_string())


if __name__ == '__main__':
    main()
