"""Offline paired replay. See DayT_v0701_LotBreakout.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_lot_gap import OUT as PRIOR, LotGap, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0701_LotBreakout import LotBreakout

OUT = cost.ROOT / 'lot_breakout'
KEY = ['group', 'code', 'start', 'slip', 'pct']
MODES = {'close5': {}, 'close3': dict(rise=.03), 'close8': dict(rise=.08),
         'twice': dict(confirm=2), 'quote5': dict(use_quote=True), 'long5': {}}


def sample(args):
    job, rows = args
    group, code, folder = job
    if group == 'extended':
        b = extend()
    else:
        b = load_sample('history' if group.startswith('pool') else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    records = []
    for row in rows:
        start = days.index(row['start'])
        end = start+480 if group.startswith('pool') else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        hits = {}
        for mode in ['main', 'long', *MODES]:
            if row['pct'] != 100 and mode not in ('main','close5'):
                continue
            gap = LotGap(wait=40 if mode in ('long','long5') else 20)
            policy = LotBreakout(gap, b['previous'], **MODES[mode]) if mode in MODES else gap
            result, trades, curve = cost.run(
                local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                cash_start=round(2141.58*row['pct']/100, 2), slip=row['slip'], guard=policy, timing=policy)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            values = [result.net.iloc[0], result.dd.iloc[0], curve[-60*240-1]/curve[0]-1]
            for suffix, value in zip(('', '_dd', '_early'), values):
                if mode not in MODES:
                    assert abs(row[mode+suffix] - value) < 1e-9
                row[mode+suffix] = value
            if row['pct'] == 100 and not row['slip']:
                if group == 'extended':
                    trades.to_csv(OUT/(mode+'.csv'), index=False)
                for event in gap.events:
                    detail = {k:row[k] for k in KEY}
                    detail.update(event, mode=mode, day=days[event['day']])
                    if mode == 'main':
                        hit = trades[(trades.day >= detail['day']) & (trades.shares >= event['target'])]
                        if not hit.empty and (event['reached'] or event is gap.active):
                            hits[detail['day']] = hit.iloc[0]
                    if 'release' in event:
                        day = days[event['release']]
                        detail['release'] = day
                        detail['fill'] = trades.loc[trades.day == day, 'quantity'].sum()
                        if mode == 'close5' and detail['day'] in hits:
                            prior = hits[detail['day']]
                            detail['prior_hit'] = prior.day
                            detail['gap_on_hit'] = trades.loc[trades.day <= prior.day, 'shares'].iloc[-1] - prior.shares
                    if event is gap.active and result.shares.iloc[0] >= event['target']:
                        detail.update(reason='filled', reached=True)
                    records.append(detail)
    return rows, records


def main():
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    events = pd.read_csv(PRIOR/'events.csv', dtype={'start':str})
    eligible = events[events['mode'].isin(['main','long'])][KEY].drop_duplicates()
    prior = prior.merge(eligible.assign(eligible=True), how='left', on=KEY, validate='one_to_one')
    assert len(prior) == 3936
    # Until v0700 first waits, all breakout variants submit exactly its original orders.
    skip = prior[prior.eligible.isna()].copy()
    for mode in MODES:
        for suffix in ('','_dd','_early'):
            col = ('long' if mode == 'long5' else 'main') + suffix
            np.testing.assert_allclose(skip[col], skip['base'+suffix], atol=1e-9, rtol=0)
            skip[mode+suffix] = skip[col].where((skip.pct == 100) | (mode == 'close5'))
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
    pd.DataFrame([e for _,events in batches for e in events]).to_csv(OUT/'events.csv', index=False)
    means = data.groupby(['pct','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means.loc[100, ['base','main','close5','close5_dd','close3','close8','twice','quote5','long5']]).round(3).to_string())


if __name__ == '__main__':
    main()
