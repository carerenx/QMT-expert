"""Offline paired replay. See DayT_v0702_PartialBreakout.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_lot_breakout import KEY, OUT as PRIOR, LotGap, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0702_PartialBreakout import PartialBreakout

OUT = cost.ROOT / 'partial_breakout'
MODES = ['one', 'half', 'reserve', 'all_once', 'long_one']
SUFFIXES = ('', '_dd', '_early')


def sample(args):
    job, rows = args
    group, code, folder = job
    b = extend() if group == 'extended' else load_sample(
        'history' if group.startswith('pool') else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    records = []
    for row in rows:
        start = days.index(row['start'])
        end = start + 480 if group.startswith('pool') else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for mode in ['main', 'long', *MODES]:
            gap = LotGap(wait=40 if mode in ('long', 'long_one') else 20)
            policy = PartialBreakout(gap, mode) if mode in MODES else gap
            result, trades, curve = cost.run(
                local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                cash_start=round(2141.58*row['pct']/100, 2), slip=row['slip'], guard=policy, timing=policy)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            values = [result.net.iloc[0], result.dd.iloc[0], curve[-60*240-1]/curve[0]-1]
            for suffix, value in zip(SUFFIXES, values):
                if mode not in MODES:
                    assert abs(row[mode+suffix] - value) < 1e-9
                row[mode+suffix] = value
            if row['pct'] != 100 or row['slip']:
                continue
            if group == 'extended':
                trades.to_csv(OUT/(mode+'.csv'), index=False)
            if mode in ('main', 'long'):
                hits = {}
                for event in gap.events:
                    if event['reached'] or (event is gap.active and result.shares.iloc[0] >= event['target']):
                        hit = trades[(trades.day >= days[event['day']]) & (trades.shares >= event['target'])]
                        hits[event['day'], event['target']] = hit.iloc[0]
                if mode == 'main':
                    short_hits = hits
                else:
                    long_hits = hits
                continue
            for event in gap.events:
                if 'attempt' not in event:
                    continue
                day = days[event['attempt']]
                detail = {k:row[k] for k in KEY}
                detail.update(event, mode=mode, day=days[event['day']], attempt=day)
                fill = trades.loc[trades.day == day, 'quantity'].sum()
                detail['bought'] = max(0, fill - event['normal'])
                hits = long_hits if mode == 'long_one' else short_hits
                hit = hits.get((event['day'], event['target']))
                if hit is not None:
                    detail['hit'] = hit.day
                    detail['shortfall'] = hit.shares - trades.loc[trades.day <= hit.day, 'shares'].iloc[-1]
                records.append(detail)
    return rows, records


def main():
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    assert len(prior) == 3936 and not prior.duplicated(KEY).any()
    # Without a v0700 waiting event, no partial purchase is possible.
    skip = prior[prior.eligible.isna()].copy()
    for mode in MODES:
        for suffix in SUFFIXES:
            col = ('long' if mode == 'long_one' else 'main') + suffix
            np.testing.assert_allclose(skip[col], skip['base'+suffix], atol=1e-9, rtol=0)
            skip[mode+suffix] = skip[col]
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
    print((100*means.loc[100, ['base','main','close5','one_dd',*MODES]]).round(3).to_string())


if __name__ == '__main__':
    main()
