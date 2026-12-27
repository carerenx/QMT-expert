"""Offline, issuer-verified listing dates for the held events only. See V193.md."""
from order_guard import guard

# Key is (security, ex date). Values are new shares per ten and first trading date.
LISTINGS = {
    ("600570","2022-08-18"):(3,"2022-08-19"),
    ("002881","2022-06-10"):(3,"2022-06-10"),
    ("002030","2021-05-19"):(6,"2021-05-19"),
}


def release(code,day,split,quantity,calendar):
    guard((code,day) in LISTINGS,"unverified listing")
    units,first = LISTINGS[code,day]
    guard(split==1+units/10,"split ratio mismatch")
    guard(first>=day and first in calendar,"listing outside calendar")
    guard(quantity*units%10==0,"fractional entitlement unverified")
    return first,quantity*units//10


def restrict(previous,current,actions,calendar):
    day = current["day"]
    policy = previous.get("listing_policy")
    if policy=="legacy":
        guard(not previous.get("locks"),"unexpected locked inventory")
        current.update(listing_policy=policy)
        return
    guard(policy=="verified" and type(previous.get("locks")) is dict,"unverified listing policy")
    locks = {}
    for code,item in previous["locks"].items():
        first,qty = release(code,item["ex"],item["split"],item["base"],calendar)
        guard(item["ex"]<=previous["day"]<first and qty==item["qty"] and
              qty<=previous["positions"].get(code,0),"invalid locked inventory")
        if day<first:
            locks[code] = item
    for code,n in previous["positions"].items():
        split = actions.get(code,{}).get("split",1)
        if split==1 and (code,day) not in LISTINGS:
            continue
        guard(code not in locks,"overlapping locks")
        first,qty = release(code,day,split,n,calendar)
        guard(current["positions"][code]==n+qty,"incorrect entitlement")
        if first>day:
            locks[code] = dict(ex=day,split=split,base=n,qty=qty)
    for code,item in locks.items():
        remaining = current["positions"][code]-item["qty"]
        guard(remaining>=0,"negative available inventory")
        if remaining:
            current["sellable"][code] = remaining
        else:
            del current["sellable"][code]
    current.update(listing_policy=policy,locks=locks)
