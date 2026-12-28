"""Paired v0698 minute replay. See DayT_v0698_CostReserve.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_reentry_loss import OUT as PRIOR, ReentryLoss, WINDOWS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0695_RestockBudget import affordable_sale
from Stragety.MiniQMT_Stragety.DayT.DayT_v0698_CostReserve import CostReserve

OUT = cost.ROOT / 'cost_reserve'
RULES = {'half10': None, 'cost0': 0., 'cost5': .05, 'cost10': .10, 'pause': 'pause'}


def legs(b, start, end, trades):
    days = b['days'][start:end]
    price = b['open'][start:end, 5]
    qty = trades.set_index('day').quantity.reindex(days, fill_value=0).to_numpy(dtype=float)
    held = 200 + qty.cumsum()
    # Mark at consecutive 09:36 opens. Include dividends received before the next order.
    change = np.diff(np.r_[price, b['close'][end-1,-1]]) + np.r_[b['div'][start+1:end], 0.]
    execution = (qty * price).sum() - (trades.quantity * trades.price + trades.fee).sum()
    return held, held * change, execution


def compare(b, start, end, slip, key):
    row = key.copy()
    base, trades, curve = cost.run(b, cost.PARAMS, start=start, end=end, slip=slip,
                                   trace=True, strict_volume=True)
    initial = curve[0]
    stock, pnl, execution = legs(b, start, end, trades)
    row['base'] = base.net.iloc[0]
    row['base_dd'] = base.dd.iloc[0]
    row['base_early'] = curve[-60*240-1]/initial-1
    for name, margin in RULES.items():
        if name != 'half10' and not triggered:
            for suffix in ('', '_dd', '_early', '_active', '_free', '_under', '_fees', '_gap', '_sold'):
                row[name+suffix] = row['half10'+suffix]
            continue
        cycle = ReentryLoss()
        policy = CostReserve(cycle, affordable_sale, b['previous'], margin)
        result, fills, curve = cost.run(b, cost.PARAMS, start=start, end=end, slip=slip,
                                        trace=True, strict_volume=True, guard=cycle, timing=policy)
        if name == 'half10':
            triggered = bool(policy.active)
        assert fills.cash.ge(0).all() and fills.shares.ge(0).all()
        held, gross, expense = legs(b, start, end, fills)
        active = np.array([i in policy.active for i in range(start,end)])
        delta = (gross - pnl) / initial
        row[name] = result.net.iloc[0]
        row[name+'_dd'] = result.dd.iloc[0]
        row[name+'_early'] = curve[-60*240-1]/initial-1
        row[name+'_active'] = delta[active].sum()
        row[name+'_free'] = delta[~active].sum()
        row[name+'_under'] = delta[(held < stock) & ~active].sum()
        row[name+'_fees'] = (expense-execution)/initial
        row[name+'_gap'] = ((held < stock) & ~active).sum()
        row[name+'_sold'] = -np.minimum(0, np.diff(np.r_[200, held])[active]).sum()
        assert abs(row[name]-row['base']-delta.sum()-row[name+'_fees']) < 1e-9
        if key['group'] == 'extended' and not slip:
            fills.to_csv(OUT/(name+'.csv'), index=False)
    return row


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
            rows.append(compare(local, start, end, slip, key))
    return rows


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [row for batch in workers.map(sample, jobs()) for row in batch]
    data = pd.DataFrame(rows)
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    match = data.merge(prior, on=['group','start','code','slip'], validate='one_to_one')
    assert len(data) == len(match) == len(prior) == 1310
    for col in ['base','base_dd','half10','half10_dd','half10_early']:
        np.testing.assert_allclose(match[col+'_x'], match[col+'_y'], atol=1e-9, rtol=0)
    b = extend()
    for slip in (0,1):
        key = dict(group='extended', code='601869.SH', start=b['days'][0], slip=slip)
        rows.append(compare(b, 0, len(b['days']), slip, key))
    data = pd.DataFrame(rows)
    data.to_csv(OUT/'accounts.csv', index=False)
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means[['base','half10','cost0','cost5','cost10','pause']]).round(3).to_string())


if __name__ == '__main__':
    main()
