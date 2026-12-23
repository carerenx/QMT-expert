"""Offline paired replay. See DayT_v0690_ReclaimGuard.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_attribution import signals
from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from backtest.fiber_regime import index_history
from Stragety.MiniQMT_Stragety.DayT.DayT_v0674_Flat import indicators, targets
from Stragety.MiniQMT_Stragety.DayT.DayT_v0690_ReclaimGuard import guarded

OUT = cost.ROOT/'reclaim_guard'
MODES = ['base', 'quarter', 'protect', 'volume', 'relative', 'both', 'combined', 'two', 'retest']


def features(b, index):
    history = b['history']
    market = index.loc[history.index]
    assert market.notna().all()
    dates = history.index[59:]
    daily = pd.Series(b['volume'].sum(axis=1), index=b['days'])
    ratio = daily / daily.shift().rolling(20).mean()
    relative = history.pct_change(20) - market.pct_change(20)
    return ratio.reindex(dates).to_numpy(), relative.loc[dates].to_numpy()


def sample(job, index):
    group, code, _ = job
    b = load_sample(*job)
    history = b['history'].iloc[59:]
    state = signals(b)[0]
    ratio, strength = features(b, index)
    volume = ratio > 1
    relative = strength > 0
    both = volume & relative
    any_day = np.ones(len(state), dtype=bool)
    plans = {'base': state}
    events = []
    for name, mask in [('quarter', any_day), ('protect', any_day), ('volume', volume),
                       ('relative', relative), ('both', both), ('combined', both)]:
        plans[name], entries = guarded(state, history.to_numpy(), mask, name in ('protect', 'combined'))
        if name == 'protect':
            for event in entries:
                i = event['entry']
                j = event['failure']
                assert np.isfinite(ratio[i]) and np.isfinite(strength[i])
                events.append(dict(group=group, code=code, signal=history.index[i],
                                   ratio=ratio[i], strength=strength[i],
                                   failed=history.index[j] if j is not None else None))
    for mode in ('two', 'retest'):
        plans[mode], _ = guarded(state, history.to_numpy(), any_day, True, mode)
    rows = []
    matched = round(2141.58 * b['open'][0, 0] / 32.08, 2)
    for account, cash in [('fixed', 2141.58), ('matched', matched)]:
        for slip in (0, 1):
            row = dict(group=group, code=code, account=account, slip=slip)
            cache = {}
            for name, plan in plans.items():
                key = plan.tobytes()
                if key not in cache:
                    result, trades, curve = cost.run(
                        b, cost.PARAMS, trace=True, strict_volume=True, slip=slip,
                        instructions=plan, cash_start=cash)
                    assert abs(curve[-1]-result.iloc[0].end) < 1e-5
                    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                    cache[key] = result.iloc[0], trades
                r, trades = cache[key]
                row[name] = r.net
                row[name+'_dd'] = r.dd
                if group == 'fiber' and account == 'fixed' and slip == 0:
                    trades.to_csv(OUT/f'{name}.csv', index=False)
            rows.append(row)
    return rows, events


def windows(job):
    b = load_sample(*job)
    values = indicators(b['history'])
    rows = []
    for first in ['20200601', '20230103']:
        i = list(b['days']).index(first)
        if rows:
            assert rows[-1]['last'] < first
        w = {k: v[i:i+480] for k, v in b.items() if k != 'history'}
        w['history'] = b['history'].iloc[i:i+539]
        w['div'] = w['div'].copy()
        w['div'][0] = 0.
        # Reset holdings and peak, retain all preceding observations for the rolling low.
        state = targets(values, i, i+480, False)[i:i+480]
        closes = w['history'].to_numpy()[59:]
        plans = {'base': state}
        for mode in ('first', 'two', 'retest'):
            plans[mode], _ = guarded(state, closes, np.ones(480, dtype=bool), True, mode)
        for slip in (0, 1):
            row = dict(code=job[1], start=first, last=w['days'][-1], slip=slip)
            cache = {}
            for name, plan in plans.items():
                key = plan.tobytes()
                if key not in cache:
                    result = cost.run(w, cost.PARAMS, trace=True, strict_volume=True,
                                      slip=slip, instructions=plan)[0]
                    cache[key] = result.iloc[0]
                row[name] = cache[key].net
                row[name+'_dd'] = cache[key].dd
            rows.append(row)
    return rows


def validate():
    folder = cost.ROOT/'minute_add/holdout/peak/fresh'
    codes = pd.read_csv(folder/'audit.csv').query("status=='valid'").code
    assert len(codes) == 107 and set(codes).isdisjoint(job[1] for job in sample_jobs())
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = workers.map(windows, [('history', c, folder) for c in codes])
        data = pd.DataFrame([row for batch in batches for row in batch])
    prior = pd.read_csv(folder/'accounts.csv', dtype={'start': str})
    check = data.merge(prior, on=['code', 'start', 'slip'], validate='one_to_one')
    assert len(check) == len(data) == 428
    for col in ['base', 'base_dd']:
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    data.to_csv(OUT/'windows.csv', index=False)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    ref = pd.read_csv(cost.ROOT/'reclaim'/'accounts.csv')
    index = index_history()
    jobs = sample_jobs()
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = list(workers.map(sample, jobs, [index]*len(jobs)))
    data = pd.DataFrame([row for rows, _ in batches for row in rows])
    events = pd.DataFrame([e for _, records in batches for e in records])
    keys = ['group', 'code', 'account', 'slip']
    check = data.merge(ref, on=keys, validate='one_to_one')
    assert len(check) == len(data) == len(ref) == 1108
    for col in ['base', 'base_dd', 'quarter', 'quarter_dd']:
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    data.to_csv(OUT/'accounts.csv', index=False)
    events.to_csv(OUT/'events.csv', index=False)
    means = data.groupby(['account', 'group', 'slip'])[MODES+[m+'_dd' for m in MODES]].mean()
    means.to_csv(OUT/'means.csv')
    print((100*means.loc['fixed']).round(2).to_string())
    validate()
