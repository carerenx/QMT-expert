"""Offline batch builder for the V128 buffer allocation. No order transport."""
from copy import deepcopy
import numpy as np
from order_guard import active,guard,number
from paper_core import propose
from lot_core import independent


def batch(account,minute,codes,quotes,carry_cap=None):
    guard(not active(account) and not account["halt"],"unresolved account")
    sales = set(account["opening"])-set(account["targets"])
    begin = (57 if sales else 38)+3*account["stress"]
    names = sorted(set(account["targets"])-set(account["opening"]),key=codes.index)
    if (begin<=minute<begin+20 and names and not sales.intersection(account["positions"])
            and account["budget"] is None):
        guard(minute==begin,"missed budget snapshot")
        ref = []
        bars = np.zeros((len(names),5))
        for i,c in enumerate(names):
            q = quotes[c]
            guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-2,"stale")
            guard(all(number(q[k]) and q[k]>0 for k in ("reference","close"))
                  and number(q["volume"]) and q["volume"]>=0,"bad quote")
            ref.append(q["reference"])
            bars[i,3] = q["close"]
            bars[i,4] = q["volume"]
        slot = account["cash"]/(5-len(account["positions"]))
        values = independent(list(range(len(names))),slot,bars,np.asarray(ref),account["stress"],.02)
        account = deepcopy(account)
        account["budget"] = {c:float(values[i]) for i,c in enumerate(names)}
        if carry_cap is not None and account["positions"]:
            guard(number(carry_cap) and 0<carry_cap<=1,"bad carry cap")
            value = account["cash"]
            for c,n in account["positions"].items():
                q = quotes[c]
                guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-2,"stale holding")
                guard(number(q["close"]) and q["close"]>0,"bad holding price")
                value += n*q["close"]
            for c in names:
                account["budget"][c] = min(account["budget"][c],value*carry_cap)
        guard(sum(account["budget"].values())<=account["cash"]+1e-6,"budget exceeded")
    return propose(account,minute,codes,quotes,2)
