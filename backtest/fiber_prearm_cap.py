"""Offline paired replay of the unactivated-phase trend cap. See DayT_v0719_PreArmCap.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0719_PreArmCap import PreArmCap
from backtest.fiber_account_rebuild import Allocation
from backtest.fiber_exposure_gap import HISTORY, OUT as PRIOR, STARTS, cost, extend, jobs, load_sample

OUT = cost.ROOT / 'prearm_cap'


def replay(job):
    group, code, folder = job
    b = extend() if group == 'extended' else load_sample('history' if group == 'history' else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    rows = []
    for first in STARTS if group == 'history' else [days[0]]:
        start = days.index(first)
        end = start + 480 if group == 'history' else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0, 1):
            row = dict(group=group, code=code, start=first, slip=slip)
            for name in ('base', 'candidate'):
                policy = None if name == 'base' else PreArmCap(b['history'])
                r, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end,
                                            trace=True, strict_volume=True, slip=slip,
                                            guard=policy, timing=policy)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(curve[-1] - r.end.iloc[0]) < 1e-5
                row[name] = r.net.iloc[0]
                row[name + '_dd'] = r.dd.iloc[0]
            rows.append(row)
    return rows


def tasks():
    audit = pd.read_csv(HISTORY/'audit.csv')
    items = [('history', code, HISTORY) for code in audit.loc[audit.status == 'valid', 'code']]
    items.extend(j for j in jobs() if j[0] == 'recent')
    items.append(('extended', '601869.SH', None))
    return items


def assess(data):
    """Per-window, per-slip means and the paired per-stock difference on the main check."""
    cross = data[data.group != 'extended']
    table = cross.groupby(['start', 'slip'])[['base', 'candidate', 'base_dd', 'candidate_dd']].mean()
    table['gain'] = table.candidate - table.base
    table['risk'] = table.candidate_dd - table.base_dd
    main = cross[cross.slip == 1].pivot_table(index='code', columns='start', values=['base', 'candidate'])
    paired = main['candidate'] - main['base']
    stock = paired.mean(axis=1)
    rng = np.random.default_rng(719)
    means = rng.choice(stock.to_numpy(), size=(10000, len(stock))).mean(axis=1)
    low, high = np.quantile(means, [.025, .975])
    trimmed = stock.sort_values().iloc[:-3].mean()
    strict = ((table.gain >= -.01).all() and (table.risk <= 0).all())
    return table, dict(mean=stock.mean(), low=low, high=high, trimmed=trimmed,
                       passed=bool(strict and trimmed > 0 and low > 0))


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        data = pd.DataFrame([row for batch in workers.map(replay, tasks()) for row in batch])
    keys = ['group', 'code', 'start', 'slip']
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start': str})
    assert len(data) == len(prior) == 1578
    assert not data.duplicated(keys).any()
    data.to_csv(OUT/'accounts.csv', index=False)
    table, stats = assess(data)
    table.to_csv(OUT/'groups.csv')
    print((table*100).round(5).to_string())
    print(stats)
    print('long', data.query("group == 'extended'")[['slip', 'base', 'base_dd', 'candidate', 'candidate_dd']].to_string(index=False))


if __name__ == '__main__':
    main()
