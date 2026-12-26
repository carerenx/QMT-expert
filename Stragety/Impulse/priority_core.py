"""V117 prior-only ordering and incomplete-quote checks. No execution."""
import numpy as np
from observation_core import require,series


def rankings(prior):
    codes = prior["codes"]
    shape = (20,len(codes))
    ratios = series(prior["close"],shape,True)/series(prior["reference"],shape,True)
    amount = series(prior.get("upper",prior["turnover"]),shape,False)
    require(np.all(amount>=series(prior["turnover"],shape,False)),"reversed bounds")
    candidates = np.flatnonzero(np.median(amount,axis=0)>=1e8)
    candidates = candidates[candidates!=0]
    scores = dict(dip=np.std(np.log(ratios),axis=0,ddof=1),jump=np.prod(ratios[:10],axis=0))
    return {mode:[codes[j] for j in candidates[np.argsort(-v[candidates],kind="stable")]]
            for mode,v in scores.items()}


def resolve_prefix(order,lookup):
    """Only confirmed exclusions can be skipped. None denotes unresolved eligibility."""
    picks = []
    for n,c in enumerate(order,1):
        valid = lookup(c)
        if valid is None:
            return dict(targets=None,review=c,depth=n)
        require(type(valid) is bool,"eligibility must be confirmed")
        if valid:
            picks.append(c)
            if len(picks)==5:
                return dict(targets=picks,review=None,depth=n)
    return dict(targets=picks,review=None,depth=len(order))


def feasible(order,reference):
    """Only use verified same-day references. Keep borderline cases."""
    result = []
    for c in order:
        ref = reference[c]
        require(np.isfinite(ref) and ref>0,"invalid reference")
        if ref*1.093>=3-1e-9 and ref*.907<=90+1e-9:
            result.append(c)
    return result
