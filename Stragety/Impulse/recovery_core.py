"""Offline V157 input scheduling and remaining-cash allocation. No transport."""
from math import fsum
import numpy as np
import pandas as pd
from order_guard import guard,number


def add_budget(cash,opening,targets,quotes):
    guard(number(cash) and cash>=0 and len(set(targets))==len(targets)==5,"invalid refill")
    guard(set(opening)<=set(targets) and set(quotes)==set(targets),"unexpected holding")
    values = {}
    for c in targets:
        n = opening.get(c,0)
        price = quotes[c]["close"]
        guard(type(n) is int and n>=0 and number(price) and price>0,"invalid position or price")
        values[c] = n*price
    slot = (cash+fsum(values.values()))/5
    gaps = {c:max(0.,slot-values[c]) for c in targets}
    total = fsum(gaps.values())
    multiplier = min(1.,cash/total) if total else 0.
    result = {c:v*multiplier for c,v in gaps.items()}
    guard(fsum(result.values())<=cash+1e-6,"overcommitted top-up")
    return result


def recovery(m,day):
    i = m.days.get_loc(day)
    price = m.bars[i,30,0,3]
    assert m.codes[0]=="510300" and i>=1 and i+2<len(m.days)
    assert price>0 and m.bars[i,30,0,4]>0
    ratios = m.close[i+1:i+3,0]/m.reference[i+1:i+3,0]
    change = (m.close[i,0]/price)*np.prod(ratios)-1.
    assert np.isfinite(change)
    return float(change)


def budgets(m,plans,signals):
    half = dict.fromkeys(plans.index,1.)
    fixed = half.copy()
    confirmed = half.copy()
    every = set()
    selected = set()
    records = []
    for item in signals.itertuples():
        if item.mode!="dip":
            continue
        k = plans.index.get_loc(item.day)
        window = plans.index[k:k+12]
        assert len(window)>3 and all(half[d]==1. for d in window)
        assert all(row==item.picks.split() for row in plans.loc[window].values.tolist())
        change = recovery(m,item.day)
        positive = change>1e-12
        every.add(window[3])
        if positive:
            selected.add(window[3])
        for n,day in enumerate(window):
            half[day] = .5
            if n<3:
                fixed[day] = .5
            if n<3 or not positive:
                confirmed[day] = .5
        records.append(dict(day=item.day,asof=window[2],refill=window[3],end=window[-1],
                            complete=len(window)==12,change=change,confirmed=positive))
    arms = dict(full=(None,set()),half=(half,set()),fixed=(fixed,every),confirmed=(confirmed,selected))
    return arms,pd.DataFrame(records)
