"""Offline study. See DayT_v0694_RecoverySteps.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_regime import index_history
from backtest.fiber_start_trend import WINDOWS, cost, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0694_RecoverySteps import RecoverySteps, rising

OUT = cost.ROOT/'recovery_steps'
MODES = ['age60', 'steps', 'stock', 'market', 'both']


def attribute(b, start, end, trades, limits, curve):
    # Mark at the common 09:36 open, then carry actual shares to the next mark.
    base, original, benchmark = cost.run(b, cost.PARAMS, start=start, end=end,
                                          trace=True, strict_volume=True)
    days = b['days'][start:end]
    price = b['open'][start:end, 5].round(2)
    assert (price > 0).all()
    change = np.diff(np.r_[price, b['close'][end-1, -1]])
    change[:-1] += b['div'][start+1:end]
    stage = np.array([limits.get(i, 0) for i in range(start, end)])
    exposure = np.zeros(len(days))
    fees = 0.
    for sign, fills in [(1, trades), (-1, original)]:
        if fills.empty:
            exposure += sign*200
            continue
        marked = fills.set_index('day').reindex(days)
        np.testing.assert_allclose(marked.price.dropna(), price[marked.price.notna()], atol=1e-6, rtol=0)
        exposure += sign*marked.shares.ffill().fillna(200).to_numpy()
        fees += sign*fills.fee.sum()
    delta = change*exposure
    assert abs(delta.sum()-fees-(curve[-1]-benchmark[-1])) < 1e-5
    row = dict(reference=base.net.iat[0], fee_effect=-fees/curve[0])
    for name, cap in [('restricted', 200), ('partial', 300), ('free', 0)]:
        mask = stage == cap
        row[name+'_effect'] = delta[mask].sum()/curve[0]
        row[name+'_short_days'] = int((mask & (exposure < 0)).sum())
    return row


def sample(job, index):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    h = b['history']
    assert (h.index[59:] < np.asarray(days)).all()
    stock = rising(h)
    market = rising(index.loc[h.index])
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        matched = round(2141.58*b['open'][start, 0]/32.08, 2)
        for account, cash in [('fixed', 2141.58), ('matched', matched)]:
            for slip in (0, 1):
                row = dict(group=group, code=code, start=first, account=account, slip=slip)
                for mode in MODES:
                    if mode == 'age60' or row['triggers']:
                        policy = RecoverySteps(mode, stock, market)
                        result, trades, curve = cost.run(
                            local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                            guard=policy, timing=policy, slip=slip, cash_start=cash)
                        r = result.iloc[0]
                        assert abs(curve[-1]-r.end) < 1e-5
                        assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                        if mode == 'age60':
                            row['triggers'] = policy.triggers
                    # Without a first restriction every release policy follows the same path.
                    row[mode] = r.net
                    row[mode+'_dd'] = r.dd
                    row[mode+'_early'] = curve[-60*240-1]/curve[0]-1
                    if mode == 'steps':
                        row['partial'] = policy.partial
                        row['released'] = policy.released
                        if account == 'fixed' and slip == 0:
                            row.update(attribute(local, start, end, trades, policy.limits, curve))
                    if group == 'fiber' and account == 'fixed' and slip == 0:
                        trades.to_csv(OUT/f'{mode}.csv', index=False)
                rows.append(row)
    return rows


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(cost.ROOT/'recovery_age'/'accounts.csv', dtype={'start':str})
    items = jobs()
    index = index_history()
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.DataFrame([r for batch in workers.map(sample, items, [index]*len(items)) for r in batch])
    keys = ['group','code','start','account','slip']
    check = data.merge(prior, on=keys, validate='one_to_one')
    assert len(check) == len(data) == len(prior) == 2620
    mask = check.reference.notna()
    np.testing.assert_allclose(check.loc[mask, 'reference'], check.loc[mask, 'base'], rtol=0, atol=1e-9)
    for col in ('age60', 'age60_dd', 'age60_early'):
        np.testing.assert_allclose(check[col+'_x'], check[col+'_y'], rtol=0, atol=1e-9)
    data = data.merge(prior[keys+['base','base_dd','base_early','early_end']], on=keys)
    data.to_csv(OUT/'accounts.csv', index=False)
    means = data.groupby(['account','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    cols = ['base']+MODES
    print((100*means.loc['fixed', 0][cols+[m+'_dd' for m in cols]]).round(2).to_string())
