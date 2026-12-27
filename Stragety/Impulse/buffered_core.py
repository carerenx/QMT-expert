"""Offline batch builder for the V128 buffer allocation. No order transport."""
from copy import deepcopy
import numpy as np
from order_guard import quote_age,active,guard,number
from paper_core import propose
from lot_core import independent


def allocate_budget(account,minute,codes,quotes,carry_cap=None,exposure=1.,shortage=None,entry_cap=None):
    guard(not active(account) and not account["halt"],"unresolved account")
    if entry_cap is not None:
        guard(carry_cap is None and number(entry_cap) and 0<entry_cap<=1,"bad entry cap")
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
            guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-quote_age(account),"stale")
            guard(all(number(q[k]) and q[k]>0 for k in ("reference","close"))
                  and number(q["volume"]) and q["volume"]>=0,"bad quote")
            ref.append(q["reference"])
            bars[i,3] = q["close"]
            bars[i,4] = q["volume"]
        guard(number(exposure) and 0<=exposure<=1,"bad exposure")
        budget = account["cash"]
        if exposure<1:
            held = 0.
            for c,n in account["positions"].items():
                q = quotes[c]
                guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-quote_age(account),"stale holding")
                guard(number(q["close"]) and q["close"]>0,"bad holding price")
                held += n*q["close"]
            budget = max(0.,exposure*(budget+held)-held)
        slot = budget/(5-len(account["positions"]))
        values = independent(list(range(len(names))),slot,bars,np.asarray(ref),account["stress"],.02)
        if exposure<1 and shortage is not None:
            values = shortage.assign(account,names,slot,bars,ref,values)
        account = deepcopy(account)
        account["budget"] = {c:float(values[i]) for i,c in enumerate(names)}
        cap = carry_cap if account["positions"] and carry_cap is not None else entry_cap
        if cap is not None:
            guard(number(cap) and 0<cap<=1,"bad carry cap")
            value = account["cash"]
            for c,n in account["positions"].items():
                q = quotes[c]
                guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-quote_age(account),"stale holding")
                guard(number(q["close"]) and q["close"]>0,"bad holding price")
                value += n*q["close"]
            for c in names:
                account["budget"][c] = min(account["budget"][c],value*cap)
        guard(sum(account["budget"].values())<=budget+1e-6,"budget exceeded")
    return account


def batch(account,minute,codes,quotes,carry_cap=None,exposure=1.,shortage=None,entry_cap=None):
    account = allocate_budget(account,minute,codes,quotes,carry_cap,exposure,shortage,entry_cap)
    return propose(account,minute,codes,quotes,2)
