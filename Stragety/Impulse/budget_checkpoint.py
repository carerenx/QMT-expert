"""Pin a single simulated buying budget at the execution snapshot. V151.md, no transport."""
from copy import deepcopy
from buffered_core import allocate_budget
from order_guard import quote_age,guard,active,number,refill_day
from recovery_checkpoint import POLICIES,exposure,roll_evidence
from recovery_core import add_budget
from shortage_core import Shortage


def roll_policy(previous,current,signal):
    mode = signal["mode"]
    left = signal["remaining"]
    if previous["remaining"]:
        guard(mode==previous["mode"] and current["targets"]==previous["targets"] and
              left==previous["remaining"]-1,"broken holding period")
    else:
        guard(left=={"cash":0,"jump":2,"dip":11}[mode],"not a fresh trigger")
    guard(mode=="cash" or len(current["targets"])==5,"incomplete target list")
    current.update(budget_policy=previous["budget_policy"],mode=mode,remaining=left)
    if current["budget_policy"] in POLICIES:
        roll_evidence(previous,current,signal)


def pin_budget(state,codes,stamp,*,minute,quotes):
    guard(not state["sealed"] and not state["halt"],"session unavailable")
    if "budget_stamp" in state:
        guard(state["budget_stamp"]==stamp,"conflicting budget snapshot")
        return state,False
    targets = set(state["targets"])
    opening = set(state["opening"])
    selling = opening-targets
    expected = (57 if selling else 38)+3*state["stress"]
    guard(type(minute) is int and minute==expected,"wrong budget minute")
    refill = refill_day(state)
    guard((targets-opening or refill) and state["budget"] is None,"no budget needed")
    guard(not active(state) and set(state["positions"])==opening & targets,"sale incomplete")
    guard(isinstance(quotes,dict) and set(quotes)==targets,"incomplete quotes")
    for c,q in quotes.items():
        guard(q["code"]==c and q["day"]==state["day"] and type(q["minute"]) is int and
              q["minute"]==minute-quote_age(state),"stale quote")
        guard(number(q["reference"]) and q["reference"]>0 and number(q["close"]) and
              q["close"]>0 and number(q["volume"]) and q["volume"]>=0,"invalid quote")
    policy = state["budget_policy"]
    guard(policy in ("full","half","lots")+POLICIES,"bad policy")
    ratio = .5 if state["mode"]=="dip" and policy!="full" else 1.
    allocator = Shortage(codes,None) if policy=="lots" else None
    if policy in POLICIES:
        ratio = exposure(state)
    if refill:
        updated = deepcopy(state)
        updated["budget"] = add_budget(state["cash"],state["positions"],state["targets"],quotes)
    else:
        updated = allocate_budget(state,minute,codes,quotes,exposure=ratio,shortage=allocator,
                                  entry_cap=.25 if policy=="limited" else None)
    needed = targets if refill else targets-opening
    guard(updated["budget"] is not None and set(updated["budget"])==needed,"missing allocation")
    updated.update(budget_stamp=stamp,initial_budget=updated["budget"].copy())
    return updated,True
