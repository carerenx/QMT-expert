"""Offline paired minute replay. See DayT_v0705_PeakAge.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_reentry_loss import OUT as PRIOR, WINDOWS, cost, extend, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0705_PeakAge import PeakAge

OUT = cost.ROOT / 'peak_age'
RULES = {'fixed': (0,.125), 'age10': (10,.125), 'age5': (5,.125),
         'age20': (20,.125), 'mild': (10,.15)}


def compare(b, start, end, key):
    row = key.copy()
    records = []
    days = b['days']
    for name, params in [('base', None), *RULES.items()]:
        # Every age-dependent exit also passes the unconditional 12.5% test
        # until the two paths first differ.
        if name not in ('base', 'fixed') and not row['fixed_count']:
            for suffix in ('', '_dd', '_count', '_early'):
                row[name+suffix] = row['base'+suffix]
            continue
        policy = PeakAge(*params) if params else None
        result, trades, curve = cost.run(b, cost.PARAMS, start=start, end=end,
                                         trace=True, strict_volume=True, slip=key['slip'], guard=policy)
        assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
        assert abs(curve[-1] - result.end.iloc[0]) < .0001
        row[name] = result.net.iloc[0]
        row[name+'_dd'] = result.dd.iloc[0]
        row[name+'_early'] = curve[-60*240-1]/curve[0]-1
        row[name+'_count'] = len(policy.signals) if policy else 0
        if not key['slip'] and key['group'] == 'extended':
            trades.to_csv(OUT/(name+'.csv'), index=False)
        if name == 'age10' and not key['slip']:
            for offset, age, drop in policy.signals:
                i = start + offset
                decision = days[i]
                h = b['history']
                info = dict(key, signal=h.index[59+i], decision=decision, age=age, drop=drop,
                            sold=-trades.loc[trades.day == decision, 'quantity'].sum())
                # Diagnostic only. Exclude returns without a complete forward window.
                for length in (5, 20, 60):
                    if i + length <= end:
                        j = i + length - 1
                        future = h.iloc[59+j] * b['close'][j,-1] / b['previous'][j]
                        info[f'forward{length}'] = future / h.iloc[59+i] - 1
                records.append(info)
        if key['code'] in ('601222.SH','600415.SH') and not key['slip'] and name in ('base','age10'):
            trades.to_csv(OUT/f"{key['code']}_{key['start']}_{name}.csv", index=False)
    return row, records


def sample(job):
    group, code, folder = job
    historical = group.startswith('pool')
    b = load_sample('history' if historical else group, code, folder)
    days = list(b['days'])
    assert (b['history'].index[59:] < b['days']).all()
    rows = []
    for first in WINDOWS if historical else [days[0]]:
        start = days.index(first)
        end = start+480 if historical else len(days)
        assert end <= len(days)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        for slip in (0,1):
            key = dict(group=group, code=code, start=first, slip=slip)
            rows.append(compare(local, start, end, key))
    return rows


class YearAudit(PeakAge):
    """Post-hoc isolation only. Never use a chosen historical year for deployment."""
    def __init__(self, days, year):
        super().__init__()
        self.days = days
        self.year = year

    def close(self, close, prior_peak, was_full, invested, peak):
        self.wait = 10 if self.days[self.offset+1].startswith(self.year) else 10000
        return super().close(close, prior_peak, was_full, invested, peak)


def sensitivity(b):
    rows = []
    for pct in (95,98,100,102,105):
        for name in ['base','2022','2026',*range(7,16)]:
            if name == 'base':
                policy = None
            elif isinstance(name, str):
                policy = YearAudit(b['days'], name)
            else:
                policy = PeakAge(name)
            r, trades, _ = cost.run(b, cost.PARAMS, trace=True, strict_volume=True,
                                    guard=policy, cash_start=round(2141.58*pct/100,2))
            rows.append(dict(pct=pct, mode=name, end=r.end.iloc[0], net=r.net.iloc[0],
                             dd=r.dd.iloc[0], shares=r.shares.iloc[0]))
    pd.DataFrame(rows).to_csv(OUT/'sensitivity.csv', index=False)


def cooldown_audit(data):
    """A cooldown cannot change an account until its second early-exit signal."""
    paths = {(group,code):folder for group,code,folder in jobs()}
    rows = data.copy()
    for length in (60, 120):
        for suffix in ('', '_dd'):
            rows[f'pause{length}'+suffix] = rows['age10'+suffix]
    for index, row in data[data.age10_count >= 2].iterrows():
        group = row['group']
        historical = group.startswith('pool')
        if group == 'extended':
            b = extend()
        else:
            b = load_sample('history' if historical else group, row.code, paths[group,row.code])
        start = list(b['days']).index(str(row.start))
        end = start+480 if historical else len(b['days'])
        b['div'][start] = 0.
        for length in (0, 60, 120):
            result, _, _ = cost.run(b, cost.PARAMS, start=start, end=end, trace=True,
                                    strict_volume=True, slip=row.slip, guard=PeakAge(cooldown=length))
            if not length:
                assert abs(result.net.iloc[0] - row.age10) < 1e-9
                continue
            rows.loc[index, f'pause{length}'] = result.net.iloc[0]
            rows.loc[index, f'pause{length}_dd'] = result.dd.iloc[0]
    rows.to_csv(OUT/'cooldown.csv', index=False)


def main():
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        rows = [row for batch in workers.map(sample, jobs()) for row in batch]
    data = pd.DataFrame([r for r, _ in rows])
    prior = pd.read_csv(PRIOR/'accounts.csv', dtype={'start':str})
    match = data.merge(prior, on=['group','start','code','slip'], validate='one_to_one')
    assert len(data) == len(match) == len(prior) == 1310
    for col in ('base','base_dd','base_early'):
        np.testing.assert_allclose(match[col+'_x'], match[col+'_y'], atol=1e-9, rtol=0)
    b = extend()
    sensitivity(b)
    for slip in (0,1):
        key = dict(group='extended', code='601869.SH', start=b['days'][0], slip=slip)
        rows.append(compare(b, 0, len(b['days']), key))
    data = pd.DataFrame([r for r, _ in rows])
    data.to_csv(OUT/'accounts.csv', index=False)
    cooldown_audit(data)
    pd.DataFrame([e for _, events in rows for e in events]).to_csv(OUT/'signals.csv', index=False)
    means = data.groupby(['slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    print((100*means[['base','base_dd','age10_dd',*RULES]]).round(3).to_string())


if __name__ == '__main__':
    main()
