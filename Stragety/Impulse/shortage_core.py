"""One-lot budget under a binding account cap. Offline only. See V140.md."""
from itertools import combinations
from math import floor,ceil
import numpy as np


def select(priority,cost,budget):
    # Maximum count, then earliest possible original ranks.
    total = 0.
    count = 0
    for need in sorted(cost.values()):
        if total+need>budget+1e-8:
            break
        total += need
        count += 1
    chosen = []
    left = budget
    for k,c in enumerate(priority):
        needed = count-len(chosen)
        if not needed:
            break
        tail = sorted(cost[j] for j in priority[k+1:])
        if len(tail)>=needed-1 and cost[c]+sum(tail[:needed-1])<=left+1e-8:
            chosen.append(c)
            left -= cost[c]
    assert len(chosen)==count
    return chosen


def distribute(priority,cost,slot):
    budget = slot*len(priority)
    chosen = select(priority,cost,budget)
    values = dict.fromkeys(priority,0.)
    left = budget
    for k,c in enumerate(sorted(chosen,key=cost.get,reverse=True)):
        values[c] = max(cost[c],min(slot,left/(len(chosen)-k)))
        left -= values[c]
    assert left>=-1e-6
    return values


def reference(priority,cost,slot):
    # Independent exhaustive subset search followed by bisection.
    budget = slot*len(priority)
    for n in range(len(priority),-1,-1):
        chosen = next((g for g in combinations(priority,n) if sum(cost[j] for j in g)<=budget+1e-8),None)
        if chosen is not None:
            break
    lo = 0.
    hi = slot
    for _ in range(55):
        mid = (lo+hi)*.5
        if sum(max(cost[c],mid) for c in chosen)>budget+1e-8:
            hi = mid
        else:
            lo = mid
    return {c:max(cost[c],lo) if c in chosen else 0. for c in priority}


class Shortage:
    def __init__(self,codes,plans):
        self.codes = codes
        self.plans = plans
        self.log = []
        self.budgets = {}

    def order(self,priority,floors):
        return priority

    def assign(self,account,names,slot,bars,ref,values):
        if np.any(bars[:,4]<=0):
            return values
        priority = [names.index(c) for c in account["targets"] if c in names]
        floors = {}
        for i in priority:
            gross = floor(min(ref[i]*1.095,bars[i,3]*1.01)*100+1e-8)
            need = gross*(1.00052+.001*account["stress"])+max(5.,gross*.0003)
            floors[i] = ceil(need*102+1e-6)/100
        if sum(floors.values())<=slot*len(names)+1e-8:
            return values
        day = account["day"]
        assert day not in self.budgets
        priority = self.order(priority,floors)
        chosen = distribute(priority,floors,slot)
        expected = reference(priority,floors,slot)
        assert all(abs(chosen[i]-expected[i])<1e-6 for i in priority)
        self.budgets[day] = {names[i]:v for i,v in chosen.items()}
        for i in priority:
            self.log.append(dict(day=day,code=names[i],held=len(account["positions"]),slot=slot,
                                 required=floors[i],original=values[i],assigned=chosen[i]))
        return chosen

    def validate(self,date,slot,bars,ref,stress,budgets):
        indices = sorted(budgets)
        if np.any(bars[indices,4]<=0):
            return budgets
        gross = np.floor(np.minimum(ref[indices]*1.095,bars[indices,3]*1.01)*100+1e-8)
        cost = gross+gross*(.00052+stress*.001)+np.maximum(5.,gross*.0003)
        floors = dict(zip(indices,(np.floor(cost*102+1e-6)+1)/100))
        if sum(floors.values())<=slot*len(indices)+1e-8:
            return budgets
        ranking = [self.codes.index(c) for c in self.plans.loc[date] if c!="cash" and self.codes.index(c) in budgets]
        expected = reference(self.order(ranking,floors),floors,slot)
        saved = self.budgets[str(date.date())]
        assert all(abs(saved[self.codes[j]]-expected[j])<1e-6 for j in indices)
        return expected
