"""Transactional simulated minutes. No broker, orders or account access. See V152.md."""
from copy import deepcopy
from budget_checkpoint import pin_budget
from order_guard import quote_age,active,free_cash,guard,number,report,refill_day
from paper_core import propose
from rejection_guard_core import REJECTION,rejected_keys
from receipt_deadline_core import OVERDUE,overdue_keys


def begin(state):
    state.update(stepped=True,minute=36+3*state["stress"],waiting=0,skipped=False,extended=False)
    state["finished"] = set(state["opening"])==set(state["targets"]) and not refill_day(state)


def advance(previous,codes,stamp,*,minute,reports,quotes):
    guard(not previous["sealed"] and not previous["halt"],"session unavailable")
    guard(not rejected_keys(previous),"previous paired rejection")
    guard(not overdue_keys(previous),"previous paired timeout")
    guard(type(minute) is int,"invalid minute")
    if minute==previous["minute"] and "minute_stamp" in previous:
        guard(stamp==previous["minute_stamp"],"conflicting minute")
        return previous,[]
    guard(not previous["finished"] and minute==previous["minute"]+1 and minute<=111,"minute gap or closed")
    guard(type(reports) is list and type(quotes) is dict,"invalid snapshot")
    state = deepcopy(previous)
    for message in reports:
        guard(message["day"]==state["day"] and isinstance(message["args"],(tuple,list)),"wrong report")
        report(state,*message["args"])
    targets = set(state["targets"])
    opening = set(state["opening"])
    guard(set(quotes)==targets|opening,"missing quotes")
    age = quote_age(state)
    references = {}
    if "paired" in previous:
        morning = previous.get("morning_reference")
        guard(type(morning) is list and len(morning)==len(codes),"missing morning reference")
        references = dict(zip(codes,morning,strict=True))
    for c,q in quotes.items():
        guard(q["code"]==c and q["day"]==state["day"] and type(q["minute"]) is int and
              q["minute"]==minute-age,"quote time or symbol")
        guard(all(number(q[k]) and q[k]>0 for k in ("reference","close")) and
              number(q["volume"]) and q["volume"]>=0,"invalid quote")
        if "paired" in previous:
            guard(c in references and q["reference"]==references[c],"minute reference conflict "+c)
    state.update(minute=minute,minute_stamp=stamp)
    if rejected_keys(state):
        # Save all validated callbacks in this minute, then stop before proposing or releasing a new batch.
        state["halt"] = REJECTION
        return state,[]
    # A receipt arriving exactly on the last modeled minute must be processed first.
    if overdue_keys(state):
        state["halt"] = OVERDUE
        return state,[]
    pending = active(state)
    selling = opening-targets
    buying = targets if refill_day(state) else targets-opening
    unsold = selling.intersection(state["positions"])
    buy = (57 if selling else 38)+3*state["stress"]
    if minute==buy:
        state["extended"] = bool(not targets and selling and (unsold or pending))
        state["skipped"] = bool(buying and pending)
    end = buy+(40 if state["extended"] else 20)
    requests = []
    if minute<end and (not state["skipped"] or minute==buy):
        if pending and (not state["extended"] or unsold):
            state["waiting"] += 1
        if unsold and (minute<buy or state["extended"]):
            state,requests = propose(state,minute,codes,quotes,age=age,independent_sales=True,
                                     sell_only=True,exit_minutes=60 if state["extended"] else 20)
        elif buying and minute>=buy and not unsold and not state["skipped"] and not pending:
            if minute==buy:
                snapshot = {c:quotes[c] for c in targets}
                state,_ = pin_budget(state,codes,stamp,minute=minute,quotes=snapshot)
            guard("budget_stamp" in state,"unapproved budget")
            state,requests = propose(state,minute,codes,quotes,age=age)
    guard(free_cash(state)>=-1e-5,"overcommitted")
    state["finished"] = not active(state) and (minute+1>=end or state["skipped"] or
                         (not buying and not selling.intersection(state["positions"])))
    return state,requests
