"""Offline paired replay. See DayT_v0695_RestockBudget.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_recovery_steps import RecoverySteps, attribute, index_history, rising
from backtest.fiber_start_trend import WINDOWS, cost, jobs, load_sample
from Stragety.MiniQMT_Stragety.DayT.DayT_v0695_RestockBudget import RestockBudget

OUT = cost.ROOT/'restock_budget'
MODES = {'steps': None, 'r10': .10, 'r05': .05, 'r15': .15, 'pause': 0}


class Simulation(RecoverySteps):
    def __init__(self, stock, market, rebound):
        super().__init__('steps', stock, market)
        self.budget = RestockBudget(rebound)
        self.first_offer = None
        self.last_limit = None
        self.unrestricted = {}

    def orders(self, i, planned, shares, cash, quote):
        planned = super().orders(i, planned, shares, cash, quote)
        limited = self.limit is not None
        if limited and planned[0] < 0 and self.first_offer is None:
            self.first_offer = -planned[0]
        planned[0] = self.budget.apply(limited, planned[0], shares[0], cash[0], quote)
        if limited:
            self.last_limit = (self.budget.anchor, self.budget.original, i)
        elif self.last_limit is not None and self.budget.rebound == .10:
            self.unrestricted[i] = (shares[0], planned[0], quote, self.last_limit)
        return planned


def audit_gaps(data, items, index):
    """Reconstruct the first unrestricted inventory gap on each recent account."""
    missing = data.query("group=='recent' and account=='fixed' and slip==0 and r10_free_short_days>0")
    jobs_by_code = {job[1]: job for job in items}
    rows = []
    for row in missing.itertuples():
        b = load_sample(*jobs_by_code[row.code])
        h = b['history']
        policy = Simulation(rising(h), rising(index.loc[h.index]), .10)
        inventories = []
        for rule in [None, policy]:
            result, trades, _ = cost.run(b, cost.PARAMS, trace=True, strict_volume=True,
                                          guard=rule, timing=rule)
            expected = row.base if rule is None else row.r10
            assert abs(result.net.iat[0]-expected) < 1e-9
            inventories.append(trades.set_index('day').shares.reindex(b['days']).ffill().fillna(200))
        reference, actual = inventories
        gaps = [i for i in policy.unrestricted if actual.iloc[i] < reference.iloc[i]]
        assert len(gaps) == row.r10_free_short_days
        i = gaps[0]
        before, planned, quote, previous = policy.unrestricted[i]
        anchor, original, last = previous
        if planned < 0:
            reason = 'exit'
        elif before+planned < reference.iloc[i]:
            reason = 'cash'
        else:
            reason = 'unfilled'
        rows.append(dict(code=row.code, day=b['days'][i], reason=reason, before=before,
                         planned=planned, actual=actual.iloc[i], reference=reference.iloc[i],
                         anchor=anchor, quote=quote, gap_days=len(gaps), sold=row.r10_sold,
                         original=original, since_limit=i-last))
    pd.DataFrame(rows).to_csv(OUT/'gaps.csv', index=False)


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
                for name, rebound in MODES.items():
                    # Rules diverge only if the unrestricted path proposes a protective sale.
                    if name == 'steps' or row['offer']:
                        policy = Simulation(stock, market, rebound)
                        result, trades, curve = cost.run(
                            local, cost.PARAMS, start=start, end=end, trace=True, strict_volume=True,
                            guard=policy, timing=policy, slip=slip, cash_start=cash)
                        r = result.iloc[0]
                        assert abs(curve[-1]-r.end) < 1e-5
                        assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                        if name == 'steps':
                            row['offer'] = policy.first_offer or 0
                        limited = {days[i] for i in policy.limits}
                        sold = -trades.loc[trades.day.isin(limited), 'quantity'].clip(upper=0).sum()
                    row[name] = r.net
                    row[name+'_dd'] = r.dd
                    row[name+'_sold'] = sold
                    if account == 'fixed' and slip == 0 and name in ('r10', 'pause'):
                        effects = attribute(local, start, end, trades, policy.limits, curve)
                        for k, v in effects.items():
                            row[name+'_'+k] = v
                rows.append(row)
    return rows


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    prior = pd.read_csv(cost.ROOT/'recovery_steps'/'accounts.csv', dtype={'start':str})
    items = jobs()
    index = index_history()
    with ProcessPoolExecutor(max_workers=8) as pool:
        data = pd.DataFrame([r for batch in pool.map(sample, items, [index]*len(items)) for r in batch])
    keys = ['group','code','start','account','slip']
    cols = ['base','base_dd','steps','steps_dd','free_short_days','age60','age60_dd']
    check = data.merge(prior[keys+cols], on=keys, validate='one_to_one', suffixes=('', '_prior'))
    assert len(check) == len(data) == len(prior) == 2620
    for col in ['steps','steps_dd']:
        np.testing.assert_allclose(check[col], check[col+'_prior'], rtol=0, atol=1e-9)
    assert check.pause_sold.eq(0).all()
    for name in ('r10','pause'):
        ref = check[name+'_reference'].dropna()
        assert len(ref) == 655
        np.testing.assert_allclose(ref, check.loc[ref.index,'base'], rtol=0, atol=1e-9)
    check.to_csv(OUT/'accounts.csv', index=False)
    audit_gaps(check, items, index)
    means = check.groupby(['account','slip','group','start']).mean(numeric_only=True)
    means.to_csv(OUT/'means.csv')
    cols = ['base', *MODES]
    print((100*means.loc['fixed', 0][cols+[m+'_dd' for m in cols]]).round(2).to_string())
