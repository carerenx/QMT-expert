"""Offline diagnostic: python -m backtest.fiber_bank_attribution. See DayT_v0715_BankAttribution.md."""
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from backtest.fiber_choice import BANK, BankChoice, Secondary
from backtest.fiber_secondary import align
from backtest.fiber_exposure_gap import HISTORY, STARTS, cost, jobs, load_sample
from backtest.fiber_peak_budget import OUT as LONG_PRIOR

OUT = cost.ROOT / 'bank_attribution'


def pnl(days, close, div, trades, initial):
    """Daily marked profit from one leg. Dividend entitlement precedes today's orders."""
    t = trades.set_index('day')[['quantity','price','fee']].astype(float).reindex(days, fill_value=0.)
    shares = initial + t.quantity.cumsum()
    value = shares * close
    return (value.diff().fillna(value.iloc[0] - initial*close[0])
            + shares.shift(fill_value=initial)*div - t.quantity*t.price - t.fee)


def bank_profit(bank, segment, leg):
    t = pd.DataFrame(leg.orders, columns=['day','qty','price','fee']).rename(columns={'qty':'quantity'})
    profit = pnl(bank['days'][segment], bank['mark'][segment,-1], bank['div'][segment], t, 0)
    net = leg.shares*bank['mark'][segment.stop-1,-1] + leg.income - (t.price*t.quantity + t.fee).sum()
    assert abs(profit.sum()-net) < 1e-6
    return profit


def replay(job):
    group, code, folder = job
    b = load_sample(group, code, folder)
    days = list(b['days'])
    bank = align(b)
    assert np.array_equal(b['days'], bank['days'])
    assert all(np.isfinite(bank[k]).all() for k in ['mark','volume','open','div','previous'])
    assert (bank['volume'].sum(axis=1) > 0).all()
    choices = np.zeros(len(days), dtype=int)
    rows = []
    monthly = []
    for first in STARTS if group == 'history' else [days[0]]:
        start = days.index(first)
        end = start+480 if group == 'history' else len(days)
        assert end <= len(days)
        sl = slice(start, end)
        local = dict(b, div=b['div'].copy())
        local['div'][start] = 0.
        key = dict(group=group, code=code, start=first)
        row = key.copy()
        for name, delay in [('cash',False), ('filter',False), ('delayed',True), ('always',True)]:
            policy = None
            if name != 'cash':
                source = dict(bank, eligible=np.ones(len(days), dtype=bool)) if name == 'always' else bank
                leg = Secondary(source, .5)
                policy = BankChoice([leg], choices, delay)
            result, trades, curve = cost.run(local, cost.PARAMS, start=start, end=end, slip=1,
                                             strict_volume=True, trace=True, secondary=policy)
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            row[name] = result.net.iat[0]
            row[name+'_dd'] = result.dd.iat[0]
            if group == 'fiber':
                trades.to_csv(OUT/('primary_'+name+'.csv'), index=False)
            primary = pnl(days[sl], b['close'][sl,-1], local['div'][sl], trades, 200)
            if name == 'cash':
                base_primary = primary
                base = curve[240::240]
                continue
            direct = bank_profit(bank, sl, leg)
            effect = primary - base_primary
            np.testing.assert_allclose((direct+effect).cumsum(), curve[240::240]-base, atol=1e-6, rtol=0)
            row[name+'_bank'] = direct.sum()/curve[0]
            row[name+'_main'] = effect.sum()/curve[0]
            row[name+'_used'] = bool(leg.orders)
            if name == 'delayed':
                sums = direct.groupby(direct.index.str[:6]).sum()/curve[0]
                monthly.extend(dict(key, month=m, contribution=v) for m,v in sums.items())
                if group == 'fiber':
                    pd.DataFrame(leg.orders).to_csv(OUT/'long_trades.csv', index=False)
        rows.append(row)
    return rows, monthly


def isolate_first():
    """Post-hoc attribution only. Partition bank eligibility at the first sale."""
    b = load_sample('fiber', '601869.SH', None)
    bank = align(b)
    trades = pd.read_csv(OUT/'long_trades.csv', dtype={'day':str})
    first = trades.loc[trades.qty < 0, 'day'].iat[0]
    early = bank['days'] <= first
    rows = []
    for name, mask in [('first_only', early), ('skip_first', ~early)]:
        leg = Secondary(dict(bank, eligible=bank['eligible'] & mask), .5)
        policy = BankChoice([leg], np.zeros(len(early), dtype=int), True)
        r, _, _ = cost.run(b, cost.PARAMS, slip=1, strict_volume=True, trace=True, secondary=policy)
        direct = bank_profit(bank, slice(0,len(early)), leg).sum()
        rows.append(dict(mode=name, end=r.end.iat[0], shares=r.shares.iat[0], direct=direct))
    pd.DataFrame(rows).to_csv(OUT/'first.csv', index=False)


def main():
    OUT.mkdir(exist_ok=True)
    audit = pd.read_csv(HISTORY/'audit.csv')
    tasks = [('history', c, HISTORY) for c in audit.loc[audit.status == 'valid','code']]
    tasks.extend(j for j in jobs() if j[0] in ('recent','fiber'))
    with ProcessPoolExecutor(max_workers=8) as pool:
        batches = list(pool.map(replay, [j for j in tasks if j[1] != BANK]))
    data = pd.DataFrame([r for rows,_ in batches for r in rows])
    keys = ['group','code','start']
    old = pd.read_csv(HISTORY/'accounts.csv', dtype={'start':str}).assign(group='history')
    recent = pd.read_csv(LONG_PRIOR/'accounts.csv', dtype={'start':str}).query("group in ['recent','fiber']")
    prior = pd.concat([old,recent]).query('slip == 1 and code != @BANK').set_index(keys).sort_index()
    data = data.set_index(keys).sort_index()
    assert len(data) == 788 and data.index.is_unique and data.index.equals(prior.index)
    for suffix in ('', '_dd'):
        np.testing.assert_allclose(data['cash'+suffix], prior['base'+suffix], atol=1e-9, rtol=0)
    data.to_csv(OUT/'accounts.csv')
    pd.DataFrame([r for _,months in batches for r in months]).to_csv(OUT/'months.csv',index=False)
    isolate_first()
    print((data.groupby('start').mean()*100).round(4).T.to_string())


if __name__ == '__main__':
    main()
