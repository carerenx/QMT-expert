"""Conditional first-lot review for a hypothetical empty account. V215.md."""
from lot_affordability_core import evaluate,prior_cases
from order_guard import guard
from pretrade_quote_core import STEPS
from quotes94 import CODES
from watch_review_core import exact

CASH = 50000


def fresh(previous):
    return previous["mode"]=="cash" and previous["remaining"]==0 and not previous["targets"]


def summary(result):
    if result is None:
        return dict(status="incomplete")
    return {name:result[name] for name in ("codes","threshold","check","total_check","single_check")}


def night(planned,prior,state):
    day = planned["day"]
    guard(planned["asof"]==prior["dates"][-1]==state["date"]<day and prior["codes"]==CODES,"wrong history")
    if not fresh(state):
        return dict(day=day,status="prior_targets_or_clock")
    previous = dict(zip(CODES,prior["close"][-1],strict=True))
    groups = {}
    for bound in ("turnover","upper"):
        groups[bound] = {}
        for mode in ("dip","jump"):
            line = planned["queues"][bound][mode]["order"]
            guard(set(line)<=set(CODES[1:]),"unknown candidate")
            cases = prior_cases(mode,CASH,line,previous)
            groups[bound][mode] = {k:summary(v) for k,v in cases.items()}
    return dict(day=day,status="conditional_previous_close",asof=state["date"],estimates=groups)


def live_quotes(day,names,pair):
    prices = {}
    references = None
    stamp = day+"T10:00:00+08:00"
    for src in ("minute","five"):
        q = pair[src]
        guard(q["codes"]==CODES and q["complete"] is True and q["time"]==stamp and
              q["bar_times"]==[stamp]*len(CODES),"wrong snapshot")
        ref = dict(zip(CODES,q["reference"],strict=True))
        guard(references is None or ref==references,"reference mismatch")
        references = ref
        px = dict(zip(CODES,q["close"],strict=True))
        vol = dict(zip(CODES,q["volume"],strict=True))
        guard(all(vol[c]>0 and 3<px[c]<90 and abs(exact(px[c])/exact(ref[c])-1)<exact(".093")
                  for c in names),"unverified morning target")
        prices[src] = px
    return references,prices


def probe_rows(context,entries,ref,limit):
    names = context["targets"]
    guard(set(entries)<=set(STEPS),"unexpected stage")
    if set(entries)!=set(STEPS):
        return dict(status="incomplete",available=sorted(entries))
    checks = {}
    for t in STEPS:
        ctx = entries[t]["context"]
        guard(ctx["day"]==context["day"] and ctx["index"]==t and ctx["parent"]==context["parent"]
              and ctx["scope"]["mode"]==context["mode"] and ctx["scope"]["targets"]==names
              and not ctx["scope"]["carried"] and not ctx["scope"]["diagnostic"],"unrelated probe")
        for code in names:
            data = entries[t]["quotes"][code]["samples"]
            guard(len(data)==2 and [r["label"] for r in data]==(["1007","1008"] if t==38 else ["1008","1009"]),
                  "wrong labels")
            guard(all(exact(r["reference"])==exact(ref[code]) and type(r["volume"]) is int and r["volume"]>=0
                      for r in data),"invalid probe quote")
    guard(dict(entries[38]["context"],index=39)==entries[39]["context"],"probe scope changed")
    for idx,age in ((1,2),(0,3)):
        rows = {c:entries[39]["quotes"][c]["samples"][idx] for c in names}
        empty = [c for c in names if rows[c]["volume"]==0]
        thin = [c for c in names if rows[c]["volume"]<10000]
        earlier = [c for c in names if entries[38]["quotes"][c]["samples"][idx]["volume"]<10000]
        px = {c:float(rows[c]["close"]) for c in names}
        money = evaluate(context["mode"],CASH,names,ref,px)
        guard(money["threshold"]<=limit["threshold"],"ceiling conflict")
        if empty:
            status = "zero_volume_review"
        elif thin:
            status = "capacity_review"
        elif earlier:
            status = "earlier_volume_review"
        elif money["check"]:
            status = "budget_review"
        else:
            status = "within_snapshot_budget_only"
        checks[age] = dict(status=status,zero_volume=empty,below_lot_volume=thin,
                           earlier_below_lot=earlier,estimate=summary(money))
    return dict(status="two_archives",checks=checks)


def morning(previous,observed,parent,pair,entries):
    day = observed["day"]
    mode = observed["mode"]
    names = observed["targets"]
    if not fresh(previous) or observed["carried"]:
        return dict(day=day,status="prior_targets_or_clock")
    if mode=="cash":
        guard(not names,"unexpected cash targets")
        return dict(day=day,status="no_signal")
    guard(mode in ("dip","jump") and len(names)==len(set(names))==5 and set(names)<=set(CODES[1:]),
          "invalid fresh targets")
    refs,prices = live_quotes(day,names,pair)
    point = {s:summary(evaluate(mode,CASH,names,refs,px)) for s,px in prices.items()}
    limit = evaluate(mode,CASH,names,refs)
    context = dict(day=day,mode=mode,targets=names,parent=parent)
    return dict(day=day,status="review_only",mode=mode,point=point,ceiling=summary(limit),
                probe=probe_rows(context,entries,refs,limit))
