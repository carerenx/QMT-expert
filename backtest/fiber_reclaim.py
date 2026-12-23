"""Offline paired study. See DayT_v0689_Reclaim.md."""
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from backtest.fiber_attribution import signals
from Stragety.MiniQMT_Stragety.DayT.DayT_v0689_Reclaim import Reclaim, overlay

OUT = cost.ROOT/'reclaim'


def isolate():
    """Hindsight attribution only. Switch on the second early entry in isolation."""
    b = cost.load(add_new=True)
    days = list(b['days'])
    for name in ['reset', 'calendar']:
        if name == 'reset':
            class SecondOnly(Reclaim):
                exits = 0

                def close(self, close, prior_peak, was_full, invested, peak):
                    if was_full and not invested:
                        self.exits += 1
                    if self.exits != 2:
                        return invested, peak
                    return super().close(close, prior_peak, was_full, invested, peak)
            options = dict(guard=SecondOnly(.1))
        else:
            plan = signals(b)[0].copy()
            plan[days.index('20251211'):days.index('20251223')] = 2
            options = dict(instructions=plan)
        result, trades, _ = cost.run(b, cost.PARAMS, trace=True, strict_volume=True, **options)
        trades.to_csv(OUT/f'{name}.csv', index=False)
        print(name, result[['net', 'dd', 'end']].to_string(index=False))


def sample(job):
    group, code, _ = job
    b = load_sample(*job)
    state = signals(b)[0]
    closes = b['history'].to_numpy()[59:]
    plans = {'shadow': overlay(state, closes), 'quarter': overlay(state, closes, 60)}
    rows = []
    matched = round(2141.58 * b['open'][0, 0] / 32.08, 2)
    for account, cash in [('fixed', 2141.58), ('matched', matched)]:
        for slip in (0, 1):
            row = dict(group=group, code=code, account=account, slip=slip)
            for drop in [5, 10, 15]:
                policy = Reclaim(drop/100)
                result, trades, curve = cost.run(
                    b, cost.PARAMS, trace=True, strict_volume=True, slip=slip,
                    guard=policy, cash_start=cash)
                r = result.iloc[0]
                assert abs(curve[-1]-r.end) < 1e-5
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                row[f'r{drop}'] = r.net
                row[f'r{drop}_dd'] = r.dd
                row[f'entries{drop}'] = policy.entries
                if account == 'fixed' and slip == 0 and group == 'fiber':
                    trades.to_csv(OUT/f'r{drop}.csv', index=False)
            for name, plan in plans.items():
                result, trades, _ = cost.run(
                    b, cost.PARAMS, trace=True, strict_volume=True, slip=slip,
                    instructions=plan, cash_start=cash)
                row[name] = result.iloc[0].net
                row[name+'_dd'] = result.iloc[0].dd
                if account == 'fixed' and slip == 0 and group == 'fiber':
                    trades.to_csv(OUT/f'{name}.csv', index=False)
            rows.append(row)
    return rows


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    ref = pd.read_csv(cost.ROOT/'exit_break'/'accounts.csv')
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [r for batch in workers.map(sample, sample_jobs()) for r in batch]
    keys = ['group', 'code', 'account', 'slip']
    data = pd.DataFrame(rows).merge(ref[keys+['base', 'base_dd']], on=keys, validate='one_to_one')
    assert len(data) == len(ref) == len(rows) == 1108
    for drop in [5, 10, 15]:
        unchanged = data[data[f'entries{drop}'] == 0]
        for suffix in ['', '_dd']:
            assert (unchanged[f'r{drop}'+suffix]-unchanged['base'+suffix]).abs().max() < 1e-9
    data.to_csv(OUT/'accounts.csv', index=False)
    isolate()
    cols = ['base', 'base_dd', 'r10', 'r10_dd', 'shadow', 'shadow_dd', 'quarter', 'quarter_dd']
    print((100*data.groupby(['account', 'group', 'slip'])[cols].mean()).round(2).to_string())
