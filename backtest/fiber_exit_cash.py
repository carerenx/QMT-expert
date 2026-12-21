"""Offline study. See DayT_v0687_ExitCash.md."""
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from Stragety.MiniQMT_Stragety.DayT.DayT_v0687_ExitCash import ExitCash

OUT = cost.ROOT/'exit_cash'
MODES = {
    'post': {'deep', 'breakout'},
    'pre': {'initial'},
    'deep': {'deep'},
    'no_breakout': {'initial', 'deep'},
    'locked': {'locked', 'deep', 'breakout'},
    'locked_pre': {'locked'},
    'all': {'initial', 'deep', 'breakout'},
    'none': set(),
}


def sample(job):
    group = job[0]
    b = load_sample(*job)
    rows = []
    matched = round(2141.58 * b['open'][0, 0] / 32.08, 2)
    for account, cash, slip in [('fixed', 2141.58, 0), ('fixed', 2141.58, 1),
                                ('matched', matched, 0), ('matched', matched, 1)]:
        row = dict(group=group, code=job[1], slip=slip, account=account, cash=cash)
        for mode, allowed in MODES.items():
            policy = ExitCash(allowed)
            result, trades, curve = cost.run(
                b, cost.PARAMS, trace=True, strict_volume=True, slip=slip,
                guard=policy, timing=policy, cash_start=cash)
            r = result.iloc[0]
            assert abs(curve[-1]-r.end) < 1e-5
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            row[mode] = r.net
            row[mode+'_dd'] = r.dd
            row['initial_limit'] = policy.initial_limit
            if group == 'fiber' and account == 'fixed':
                trades.to_csv(OUT/f'{mode}_{slip}.csv', index=False)
        rows.append(row)
    return rows


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    ref = pd.read_csv(cost.ROOT/'attribution'/'samples.csv').query('length != 242')
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [row for batch in workers.map(sample, sample_jobs()) for row in batch]
    data = pd.DataFrame(rows)
    keys = ['group', 'code', 'slip']
    check = data.query("account == 'fixed'").merge(ref, on=keys, validate='one_to_one')
    assert len(data) == 1108 and len(check) == len(ref) == 554
    assert not data.duplicated(keys+['account']).any()
    for col, base in [('all', 'cycle_add'), ('none', 'cycle')]:
        for suffix in ['', '_dd']:
            assert (check[col+suffix]-check[base+suffix]).abs().max() < 1e-9
    data['interaction_phase'] = data['all'] - data.pre - data.post + data['none']
    data.to_csv(OUT/'accounts.csv', index=False)
    cols = list(MODES)
    stats = data.groupby(['account', 'group', 'slip'])[cols+[m+'_dd' for m in cols]+['interaction_phase']].mean()
    stats.to_csv(OUT/'summary.csv')
    print((100*stats).round(2).to_string())
