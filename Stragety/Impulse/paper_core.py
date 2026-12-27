"""Offline V108 batch intent construction. No order transport or matching."""
from copy import deepcopy
from math import ceil,floor
from order_guard import guard,number,prepare,active,free_cash,refill_day


def propose(account,minute,codes,quotes,age=1,exit_minutes=20,independent_sales=False,sell_only=False):
    """All orders for a minute use one earlier snapshot and pre-fill balances."""
    pending = active(account)
    guard(not account["halt"] and (not pending or
          (independent_sales is True and all(o["side"]<0 for o in pending.values()))),"unresolved account")
    guard(type(age) is int and age in (1,2,3),"quote age")
    guard(exit_minutes in (20,60),"invalid exit window")
    guard(type(minute) is int and 37<=minute<=99,"outside simulation")
    targets = set(account["targets"])
    opening = set(account["opening"])
    guard(len(set(codes))==len(codes) and (targets|opening)<=set(codes),"universe mismatch")
    selling = opening-targets
    delay = 3 if account["stress"] else 0
    sell_start = 37+delay
    buy_start = (57 if selling else 38)+delay
    duration = exit_minutes if not targets or sell_only else 20
    if selling and sell_start<=minute<sell_start+duration:
        side = -1
        names = (selling & set(account["positions"]))-{o["code"] for o in pending.values()}
    elif not sell_only and buy_start<=minute<buy_start+20 and not selling.intersection(account["positions"]):
        guard(not pending,"unresolved sale")
        side = 1
        names = targets if refill_day(account) else targets-opening
    else:
        return account,[]
    updated = deepcopy(account)
    proposed = []
    for c in sorted(names,key=codes.index):
        key = f"{minute}/{c}"
        if key in account["orders"]:
            continue
        if any(o["code"]==c and o["filled"]<o["qty"] and int(k.split("/")[0])+5>=minute
               for k,o in account["orders"].items()):
            continue
        q = quotes[c]
        guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-age,"snapshot mismatch")
        ref = q["reference"]
        price = q["close"]
        volume = q["volume"]
        guard(number(price) and price>0 and number(ref) and ref>0 and number(volume) and volume>=0,"bad quote")
        if not volume:
            continue
        if side>0:
            budget = account["budget"]
            slot = account["cash"]/(5-len(account["positions"])) if budget is None else budget[c]
            costs = .00052+.001*account["stress"]
            limit = floor(min(ref*1.095,price*1.01)*100+1e-8)/100
            guard(limit>0,"invalid limit")
            cash = min(slot/(1+costs+.0003),(slot-5)/(1+costs))
            need = int(cash/limit/100)*100
            # Once a slot cannot fund a lot, V92 drops it for this session.
            if need<=0:
                updated.setdefault("exhausted",[]).append(c)
                continue
        else:
            limit = ceil(max(ref*.905,price*.99)*100-1e-8)/100
            need = account["sellable"].get(c,0)
            if not need:
                continue
        capacity = int(volume*(.01 if account["stress"] else .02))
        qty = need if capacity>=need else capacity//100*100
        if qty>0 and c not in account.get("exhausted",[]):
            guard(prepare(updated,key,c,side,qty,limit),"duplicate batch")
            proposed.append((key,c,side,qty,limit))
    guard(free_cash(updated)>=-1e-5,"overcommitted")
    return updated,proposed
