"""Offline V81 countdown inference for empty accounts. No holdings or execution. V181.md."""
from datetime import date
from order_guard import guard

LEFT = frozenset(range(12))
NEXT = {"cash":0,"jump":2,"dip":11}


def step(prior,direction):
    guard(type(direction) is str and direction in (*NEXT,"unknown"),"bad mode")
    guard(bool(prior) and all(type(v) is int and v in LEFT for v in prior),"invalid countdown")
    after = {v-1 for v in prior if v>0}
    if 0 in prior:
        if direction=="unknown":
            after.update(NEXT.values())
        else:
            after.add(NEXT[direction])
    return frozenset(after)


def possible(modes):
    values = LEFT
    for mode in modes:
        values = step(values,mode)
    return values


def minimum(modes):
    # Work backwards, composing today's transition before the already known suffix.
    image = list(range(12))
    for length,mode in enumerate(reversed(modes),1):
        guard(mode in NEXT,"complete history required")
        image = [image[NEXT[mode]]]+image[:11]
        if len(set(image))==1:
            return length,image[0]
    return None,None


def before(calendar,signals,first):
    guard(type(calendar) is list and len(calendar)>0 and calendar==sorted(set(calendar)),"calendar gap")
    guard(all(date.fromisoformat(d).isoformat()==d and d>="2020-01-01" and
              date.fromisoformat(d).weekday()<5 and d<first for d in calendar),"invalid prior dates")
    guard(type(signals) is dict and set(signals)<=set(calendar),"unexpected signal date")
    states = possible([signals.get(d,"unknown") for d in calendar])
    guard(len(states)==1,"unresolved countdown")
    return next(iter(states))
