"""Offline one-lot budgeting and independent verification. See V127.md and V128.md."""
from math import ceil,floor
import numpy as np


def reserve(names,slot,bars,ref,stress,buffer=0.):
    equal = dict.fromkeys(names,slot)
    floors = {}
    for j in names:
        if bars[j,4]<=0:
            return equal
        gross = floor(min(ref[j]*1.095,bars[j,3]*1.01)*100+1e-8)
        cost = gross*(1.00052+.001*stress)+max(5.,gross*.0003)
        floors[j] = ceil(cost*(1+buffer)*100+1e-6)/100
    if sum(floors.values())>slot*len(names) or max(floors.values())<=slot:
        return equal
    left = slot*len(names)
    budgets = {}
    for j in sorted(names,key=floors.get,reverse=True):
        budgets[j] = max(floors[j],left/(len(names)-len(budgets)))
        left -= budgets[j]
    return budgets


def independent(names,slot,bars,ref,stress,buffer=0.):
    if np.any(bars[names,4]<=0):
        return dict.fromkeys(names,slot)
    gross = np.floor(np.minimum(1.095*ref[names],1.01*bars[names,3])*100+1e-8)
    cost = gross+gross*(.00052+.001*stress)+np.maximum(5.,gross*.0003)
    need = (np.floor((100+100*buffer)*cost+1e-6)+1)/100
    if need.sum()>slot*len(names) or need.max()<=slot:
        return dict.fromkeys(names,slot)
    lo = 0.
    hi = slot
    for _ in range(55):
        mid = (lo+hi)/2
        if np.maximum(need,mid).sum()>slot*len(names):
            hi = mid
        else:
            lo = mid
    return dict(zip(names,np.maximum(need,lo)))
