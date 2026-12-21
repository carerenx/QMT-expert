"""V103 rolling daily inputs and conservative eligibility checks. No I/O."""
import numpy as np
from observation_core import observe, require, series


def advance(prior,day,calendar,bar):
    codes = prior["codes"]
    n = len(codes)
    require(calendar==prior["dates"]+[day] and len(calendar)==21 and
            calendar==sorted(set(calendar)) and calendar[0]>="2020-01-01","calendar gap")
    require(bar["codes"]==codes and bar["day"]==day,"daily alignment")
    updated = dict(codes=codes,dates=calendar[1:])
    for key in ("close","reference","turnover","upper"):
        positive = key in ("close","reference")
        old = series(prior[key],(20,n),positive)
        new = series(bar[key],(n,),positive)
        updated[key] = np.vstack((old[1:],new))
    require((updated["upper"]>=updated["turnover"]).all(),"reversed bounds")
    return updated


def bounded(codes,sessions,prior,state,quote):
    low = observe(codes,sessions,prior,state,quote)
    high = observe(codes,sessions,dict(prior,turnover=prior["upper"]),state,quote)
    require(np.all(np.asarray(prior["upper"])>=np.asarray(prior["turnover"])),"reversed bounds")
    return low,high
