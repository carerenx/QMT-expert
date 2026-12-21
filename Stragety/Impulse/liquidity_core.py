"""Resolve V81 target uncertainty from verified past turnover observations only."""
import numpy as np
from observation_core import require
from rolling_core import bounded


def next_row(lower,upper):
    missing = np.flatnonzero(upper>lower)
    require(len(missing)>0,"no unresolved turnover")
    def priority(i):
        floor = lower.copy()
        cap = upper.copy()
        floor[i] = upper[i]
        cap[i] = lower[i]
        return (np.median(floor)-np.median(cap),upper[i]-lower[i],i)
    return max(missing,key=priority)


def resolve(codes,sessions,prior,state,quote,lookup):
    floor = np.array(prior["turnover"],dtype=float,copy=True)
    cap = np.array(prior["upper"],dtype=float,copy=True)
    work = dict(prior,turnover=floor,upper=cap)
    trace = []
    while True:
        low,high = bounded(codes,sessions,work,state,quote)
        if low["state"]==high["state"]:
            return low["state"],trace
        candidates = [c for c in high["state"]["targets"] if c not in low["state"]["targets"]]
        require(bool(candidates),"unresolved non-liquidity conflict")
        code = candidates[0]
        j = codes.index(code)
        i = next_row(floor[:,j],cap[:,j])
        day = sessions[i]
        record = lookup(code,day)
        require(record is not None and record["code"]==code and record["day"]==day,"missing or misaligned turnover")
        value = record["amount"]
        require(type(value) in (int,float) and floor[i,j]<=value<=cap[i,j],"turnover outside range")
        trace.append(dict(code=code,day=day,lower=floor[i,j],upper=cap[i,j],amount=value))
        floor[i,j] = value
        cap[i,j] = value
