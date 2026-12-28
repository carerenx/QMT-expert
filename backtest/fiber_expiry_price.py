"""Offline paired replay. See DayT_v0703_ExpiryPrice.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_cost_reserve import legs
from backtest.fiber_lot_gap import OUT as PRIOR, LotGap, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0703_ExpiryPrice import ExpiryPrice

OUT = cost.ROOT / 'expiry_price'
KEY = ['group', 'code', 'start', 'slip', 'pct']
RULES = {'cap5': (.05,20), 'cap0': (0.,20), 'cap10': (.10,20),
         'brief': (.05,10), 'persistent': (.05,None)}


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
        end = start+480 if group.startswith('pool') else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for mode, (premium, duration) in [('main', (0.,0)), *RULES.items()]:
            policy = ExpiryPrice(LotGap(), b['previous'], premium, duration)
            result, trades, curve = cost.run(
                local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                cash_start=round(2141.58*row['pct']/100, 2), slip=row['slip'], guard=policy, timing=policy)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            values = [result.net.iloc[0], result.dd.iloc[0], curve[-60*240-1]/curve[0]-1]
            for suffix, value in zip(('', '_dd', '_early'), values):
                if mode == 'main':
                    assert abs(row[mode+suffix] - value) < 1e-9
                row[mode+suffix] = value
            if group == 'extended' and row['pct'] == 100 and row['slip'] == 0:
                trades.to_csv(OUT/(mode+'.csv'), index=False)
            if mode == 'main':
                original = trades
                stock, gross, costs = legs(local, start, end, original)
            if mode != 'cap5':
                continue
            held, pnl, execution = legs(local, start, end, trades)
            less = held < stock
            row['under'] = ((pnl-gross)[less]).sum()/curve[0]
            row['over'] = ((pnl-gross)[~less]).sum()/curve[0]
            row['cost'] = (execution-costs)/curve[0]
            assert abs(row['cap5']-row['main']-row['under']-row['over']-row['cost']) < 1e-9
            for expiry, i, limit, basis, size in policy.blocked:
                fill = original.loc[original.day == days[i], 'quantity'].sum()
                detail = {k: row[k] for k in KEY}
                records.append(dict(detail, expiry=days[expiry], day=days[i],
                                    limit=limit, basis=basis, planned=size, original=fill))
    return rows, records


def main():
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    events = pd.read_csv(PRIOR/'events.csv', dtype={'start':str})
    eligible = events.query("mode == 'main' and reason == 'timeout'")[KEY].drop_duplicates()
    prior = prior.merge(eligible.assign(eligible=True), how='left', on=KEY, validate='one_to_one')
    assert len(prior) == 3936
    # No changed order is possible before the first original expiry.
    skip = prior[prior.eligible.isna()].copy()
    for mode in RULES:
        for suffix in ('','_dd','_early'):
            skip[mode+suffix] = skip['main'+suffix]
    for col in ('under','over','cost'):
        skip[col] = 0.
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
    pd.DataFrame([e for _,events in batches for e in events]).to_csv(OUT/'blocked.csv', index=False)
    means = data.groupby(['pct','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means.loc[100, ['base','main','long','cap5_dd',*RULES]]).round(3).to_string())


if __name__ == '__main__':
    main()
