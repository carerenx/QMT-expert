"""Snapshot-only feasibility of five simultaneous first lots. See V165.md."""
from math import floor,ceil,fsum
import numpy as np
from lot_core import reserve


def snapshot(bars,reference,exposure,capital):
    assert exposure in (.5,1.) and capital>0 and bars.shape==(5,6) and reference.shape==(5,)
    assert np.isfinite(bars).all() and np.isfinite(reference).all()
    assert min(reference)>0 and min(bars[:,3])>0 and min(bars[:,4])>=0
    prices = [floor(min(1.095*r,1.01*q)*100+1e-8) for r,q in zip(reference,bars[:,3])]
    assert min(prices)>0
    costs = [gross*1.00152+max(5.,gross*.0003) for gross in prices]
    buffers = [ceil(cost*1.02*100+1e-6)/100 for cost in costs]
    available = capital*exposure
    equal = available/5
    single = max(costs)/.25
    total = fsum(costs)/exposure
    simple = 5*max(costs)/exposure
    # With no positive snapshot volume on one name, allocation stays equal.
    allocated = min(simple,fsum(buffers)/exposure) if min(bars[:,4])>0 else simple
    bound = max(allocated,single)
    values = reserve(list(range(5)),equal,bars,reference,True,.02)
    slots = [min(values[j],.25*capital) for j in range(5)]
    assert sum(slots)<=available+1e-6
    rows = []
    for j in range(5):
        cost = costs[j]
        limit = prices[j]/100
        volume = bars[j,4]
        room = min(slots[j]/1.00182,(slots[j]-5)/1.00152)
        affordable = int(room/limit/100)>0
        capacity = int(.01*volume)>=100
        rows.append(dict(limit=limit,lot=cost,volume=volume,capacity=capacity,before_cap=values[j],
                         allowed=slots[j],affordable=affordable,ready=affordable and capacity))
    count = sum(q["affordable"] for q in rows)
    if abs(capital-bound)>.001:
        assert (count==5)==(capital>=bound)
    stats = dict(total=total,single=single,necessary=max(total,single),equal=simple,bound=bound,
                 affordable=count,ready=sum(q["ready"] for q in rows))
    return stats,rows
