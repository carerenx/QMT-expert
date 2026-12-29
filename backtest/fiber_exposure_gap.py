"""Offline attribution. Run python -m backtest.fiber_exposure_gap. See DayT_v0711_ExposureGap.md."""
from concurrent.futures import ProcessPoolExecutor
from math import comb

import numpy as np
import pandas as pd

from backtest.fiber_holdout710 import OUT as HISTORY, STARTS
from backtest.fiber_attribution import signals
from backtest.fiber_peak_budget import OUT as PRIOR, cost, extend, jobs, load_sample

OUT = cost.ROOT / 'exposure_gap'
PARTS = ['flat', 'more', 'less', 'fees', 'slippage']


def ledger(days, close, opening, div, active, passive):
    """P&L difference before and after the common 09:36 open, including ex-date cash."""
    f = pd.DataFrame(index=days)
    f['fees'] = 0.
    f['slippage'] = 0.
    for name, trades, sign in [('active', active, 1), ('passive', passive, -1)]:
        t = trades.set_index('day')[['quantity','price','fee']].astype(float).reindex(days, fill_value=0.)
        f[name] = 200 + t.quantity.cumsum()
        f['fees'] -= sign * t.fee
        f['slippage'] += sign * t.quantity * (opening - t.price)
    for key in ('flat', 'more', 'less'):
        f[key] = 0.
    for before, move in [(True, opening - np.r_[opening[0], close[:-1]] + div),
                         (False, close - opening)]:
        shares = f.active.shift(fill_value=200) if before else f.active
        baseline = f.passive.shift(fill_value=200) if before else f.passive
        pnl = (shares - baseline) * move
        f['flat'] += pnl.where(shares == 0, 0.)
        f['more'] += pnl.where(shares > baseline, 0.)
        f['less'] += pnl.where((shares > 0) & (shares < baseline), 0.)
    f['episode'] = ((f.active == 0) & (f.active.shift(fill_value=200) > 0)).cumsum()
    return f


def replay(job):
    group, code, folder = job
    b = extend() if group == 'extended' else load_sample(group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    rows = []
    for first in STARTS if group == 'history' else [days[0]]:
        start = days.index(first)
        end = start + 480 if group == 'history' else len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        sl = slice(start, end)
        for slip in (0, 1):
            row = dict(group=group, code=code, start=first, slip=slip)
            fills = {}
            equity = {}
            for name, plan in [('active', None), ('passive', np.full(len(days), 2))]:
                r, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                             instructions=plan, trace=True, strict_volume=True, slip=slip)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                fills[name] = trades
                equity[name] = curve[240::240]
                row[name] = r.net.iat[0]
                row[name+'_dd'] = r.dd.iat[0]
            f = ledger(days[sl], b['close'][sl,-1], b['open'][sl,5], local['div'][sl], **fills)
            np.testing.assert_allclose(f[PARTS].sum(axis=1).cumsum(), equity['active'] - equity['passive'],
                                       atol=1e-6, rtol=0)
            initial = curve[0]
            row.update((f[PARTS].sum()/initial).to_dict())
            episodes = f.loc[f.episode > 0].groupby('episode').flat.sum() / initial
            row.update(hold=r.hold.iat[0], episodes=len(episodes), open_end=f.active.iat[-1] == 0,
                       avoided=episodes.clip(lower=0).sum(), missed=episodes.clip(upper=0).sum(),
                       flat_days=int((f.active == 0).sum()))
            if group == 'extended' and slip == 0:
                f.to_csv(OUT/'long.csv', index_label='day')
            rows.append(row)
    return rows


def exit_effects(values):
    """Mean marginal terminal value across all possible exit-inclusion orders."""
    n = len(values).bit_length() - 1
    assert len(values) == 1 << n
    return [sum((values[m | bit] - values[m]) / (n * comb(n-1, m.bit_count()))
                for m in range(len(values)) if not m & bit)
            for bit in (1 << i for i in range(n))]


def isolate(reference):
    b = extend()
    plan = np.asarray(signals(b)[0])
    flat = plan == 0
    episode = np.cumsum(flat & ~np.r_[False, flat[:-1]])
    assert episode[-1] == 4
    rows = []
    for mask in range(16):
        keep = [i+1 for i in range(4) if mask & (1 << i)]
        targets = np.where(flat & np.isin(episode, keep), 0, 2)
        r, trades, curve = cost.run(b, cost.PARAMS, instructions=targets, strict_volume=True, trace=True)
        assert trades.cash.ge(0).all() and abs(curve[-1] - r.end.iat[0]) < 1e-6
        rows.append(dict(mask=mask, end=r.end.iat[0], net=r.net.iat[0], dd=r.dd.iat[0], shares=r.shares.iat[0]))
    table = pd.DataFrame(rows)
    np.testing.assert_allclose(table.net.iloc[[0,15]], [reference.passive, reference.active], atol=1e-9, rtol=0)
    effects = exit_effects(table.end.to_numpy())
    assert abs(sum(effects) - table.end.iat[-1] + table.end.iat[0]) < 1e-6
    table.to_csv(OUT/'subsets.csv', index=False)
    print('Exit contributions in yuan', np.round(effects, 2))


def main():
    OUT.mkdir(exist_ok=True)
    audit = pd.read_csv(HISTORY/'audit.csv')
    tasks = [('history', code, HISTORY) for code in audit.loc[audit.status == 'valid','code']]
    tasks.extend(j for j in jobs() if j[0] == 'recent')
    tasks.append(('extended','601869.SH',None))
    with ProcessPoolExecutor(max_workers=8) as pool:
        data = pd.DataFrame([row for batch in pool.map(replay, tasks) for row in batch])
    keys = ['group','code','start','slip']
    old = pd.read_csv(HISTORY/'accounts.csv', dtype={'start':str}).assign(group='history')
    other = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str}).query("group in ['recent','extended']")
    prior = pd.concat([old,other]).set_index(keys).sort_index()
    data = data.set_index(keys).sort_index()
    assert len(data) == 1578 and data.index.is_unique and data.index.equals(prior.index)
    for suffix in ('','_dd'):
        np.testing.assert_allclose(data['active'+suffix], prior['base'+suffix], atol=1e-9, rtol=0)
    data['add'] = data.passive - data.hold
    data['timing'] = data.active - data.passive
    np.testing.assert_allclose(data.timing, data[PARTS].sum(axis=1), atol=1e-9, rtol=0)
    data.to_csv(OUT/'accounts.csv')
    isolate(data.loc[('extended','601869.SH','20200403',0)])
    print((data.groupby(['group','start','slip'])[['hold','passive','active','timing',*PARTS]].mean()*100).round(3).to_string())


if __name__ == '__main__':
    main()
