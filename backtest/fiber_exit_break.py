"""Offline paired exit study. See DayT_v0688_ExitBreak.md."""
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from Stragety.MiniQMT_Stragety.DayT.DayT_v0688_ExitBreak import ExitBreak

OUT = cost.ROOT/'exit_break'


class Audit(ExitBreak):
    """Observe original exits without changing them."""
    def __init__(self, history):
        super().__init__(history, 20)
        self.exits = []

    def close(self, close, prior_peak, was_full, invested, peak):
        proposed = super().close(close, prior_peak, was_full, invested, peak)
        if was_full and not invested:
            self.exits.append((self.index-1, proposed[0], close/prior_peak-1))
        return invested, peak


def sample(job):
    group, code, _ = job
    b = load_sample(*job)
    history = b['history']
    rows = []
    events = []
    matched = round(2141.58 * b['open'][0, 0] / 32.08, 2)
    for account, cash in [('fixed', 2141.58), ('matched', matched)]:
        for slip in (0, 1):
            row = dict(group=group, code=code, account=account, slip=slip)
            for mode in ['base', 'low20', 'low10', 'low30', 'wide']:
                params = cost.PARAMS
                if mode == 'base':
                    policy = Audit(history)
                elif mode == 'wide':
                    params = params.assign(stop=.25)
                    policy = None
                else:
                    policy = ExitBreak(history, int(mode[3:]))
                result, trades, curve = cost.run(
                    b, params, trace=True, strict_volume=True, slip=slip,
                    guard=policy, cash_start=cash)
                r = result.iloc[0]
                assert abs(curve[-1]-r.end) < 1e-5
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                row[mode] = r.net
                row[mode+'_dd'] = r.dd
                if mode == 'low20':
                    row['days_deferred'] = policy.deferred
                if account == 'fixed' and slip == 0:
                    if group == 'fiber':
                        trades.to_csv(OUT/f'{mode}.csv', index=False)
                    if mode == 'base':
                        for i, deferred, drawdown in policy.exits:
                            j = 59+i
                            future = history.iloc[j+1:j+21]/history.iloc[j]-1
                            event = dict(group=group, code=code, day=history.index[j],
                                         deferred=deferred, drawdown=drawdown)
                            if len(future) == 20:
                                event.update(ret20=future.iloc[-1], worst20=future.min())
                            events.append(event)
            rows.append(row)
    return rows, events


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    ref = pd.read_csv(cost.ROOT/'exit_cash'/'accounts.csv')
    with ProcessPoolExecutor(max_workers=8) as workers:
        batches = list(workers.map(sample, sample_jobs()))
    data = pd.DataFrame([row for rows, _ in batches for row in rows])
    events = pd.DataFrame([e for _, exits in batches for e in exits])
    keys = ['group', 'code', 'account', 'slip']
    check = data.merge(ref, on=keys, validate='one_to_one')
    assert len(check) == len(data) == len(ref) == 1108
    for suffix in ['', '_dd']:
        assert (check['base'+suffix]-check['all'+suffix]).abs().max() < 1e-9
    data.to_csv(OUT/'accounts.csv', index=False)
    events.to_csv(OUT/'events.csv', index=False)
    print((100*data.groupby(['account', 'group', 'slip']).mean(numeric_only=True)
           .drop(columns='days_deferred')).round(2).to_string())
