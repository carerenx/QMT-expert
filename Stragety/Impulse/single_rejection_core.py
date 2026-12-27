"""V226. In-memory receipt branches validated against recorded fills, without order transport."""
from collections import defaultdict
from contextlib import closing
import json
import sqlite3
from minute_checkpoint import advance
from order_guard import active
from order_journal import digest,encode
from pending_receipt_core import validate_bounds
from rejection_guard_core import REJECTION
from rejection_review_core import verify


def history(path,frames):
    ticks = defaultdict(dict)
    orders = {}
    trades = defaultdict(list)
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for seq,raw in db.execute("SELECT seq,command FROM events ORDER BY seq"):
            cmd = json.loads(raw)
            if cmd.get("command")=="minute":
                day = cmd["day"]
                data = cmd["args"]
                assert ticks[day].setdefault(data["minute"],data)==data,seq
    for row in frames["orders"].itertuples():
        key = (str(row.date.date()),f"{row.minute}/{row.code}")
        assert key not in orders
        orders[key] = (row.code,row.side,row.submit,row.limit)
    for row in frames["fills"].itertuples():
        key = (str(row.date.date()),f"{row.start}/{row.code}")
        assert key in orders and row.detail==row.minute+2
        trades[key].append(row)
    return ticks,orders,trades


def inventory(initial,legs):
    cash = initial["cash"]
    pos = initial["positions"].copy()
    free = initial["sellable"].copy()
    for leg in legs:
        c = leg.code
        cash -= leg.price*leg.qty+leg.fee
        pos[c] = pos.get(c,0)+leg.qty
        assert pos[c]>=0 and cash>=-1e-5
        if pos[c]==0:
            del pos[c]
        if leg.qty<0:
            free[c] += leg.qty
            assert free[c]>=0
            if not free[c]:
                del free[c]
    return dict(cash=cash,positions=pos,sellable=free,open_keys=[])


def check_balance(result,expected):
    assert abs(result["cash"]-expected["cash"])<1e-6
    assert result["positions"]==expected["positions"] and result["sellable"]==expected["sellable"]


def experiment(m,rule,initial,evidence,key,lag,*,bounds=False):
    day = initial["day"]
    first = initial["minute"]
    cut = first+lag
    original = active(initial)
    victim = original[key]
    assert lag in (1,2) and victim["filled"]==0
    ticks,orders,trades = evidence
    accepted = set(original)-{key}
    state = initial
    for t in range(first+1,cut+1):
        source = ticks[day][t]
        receipts = [msg for msg in source["reports"] if msg["args"][0] in accepted]
        if t==cut:
            receipts.append(dict(day=day,args=[key,"rejected",0]))
        data = dict(source,reports=receipts)
        previous = state
        state,requests = advance(previous,m.codes,digest(encode(data)),**data)
        if t<cut:
            assert not state["halt"] and key in active(state)
            for new in requests:
                assert new[0] not in original and tuple(new[1:])==orders[day,new[0]]
                accepted.add(new[0])
    assert state["halt"]==REJECTION and not requests
    command = dict(command="minute",day=day,args=data)
    audit = (previous,command,state,m.codes)
    start = verify(*audit)
    assert start["rejected_at_stop"]==[key] and start["locked"] and not start["orders_allowed"]
    legs = sorted([r for k in accepted for r in trades[day,k]],key=lambda r:(r.minute,r.code))
    seen = [r for r in legs if r.detail<=cut]
    later = [r for r in legs if r.detail>cut]
    current = inventory(initial,seen)
    check_balance(start,current)
    assert len(start["fills"])==len(initial["fills"])+len(seen)
    pending = len(start["pending"])
    extra = dict(day=day,incident=start["incident"],snapshot=current,reports=[])
    assert verify(*audit,supplement=extra)["status"]==("pending" if pending else "matched")
    tail = [(t,msg) for t,args in ticks[day].items() if t>cut
            for msg in args["reports"] if msg["args"][0] in accepted]
    assert bool(tail)==bool(pending)
    expected = inventory(initial,legs)
    extra.update(snapshot=expected,reports=[msg for t,msg in tail])
    end = verify(*audit,supplement=extra)
    assert end["locked"] and not end["orders_allowed"] and end["status"]=="matched"
    assert end["terminal"][key]==["rejected",0] and len(end["fills"])==len(initial["fills"])+len(legs)
    assert all(end["terminal"][k][1]==sum(abs(r.qty) for r in trades[day,k]) for k in accepted)
    check_balance(end,expected)
    change = end["cash"]-start["cash"]
    assert abs(change+sum(r.price*r.qty+r.fee for r in later))<1e-6
    risk = validate_bounds(previous,start,end,later,victim["side"],change) if bounds else {}
    return dict(pool=m.pool,rule=rule,day=day,first=first,lag=lag,side=victim["side"],mode=initial["mode"],
                rejected=victim["code"],qty=victim["qty"],batch=len(original),extra=len(accepted)+1-len(original),
                pending=pending,later=len(later),received=len(seen),details=len(legs),change=change,
                exposure=abs(change),cash_changed=abs(change)>1e-6,position_changed=current["positions"]!=end["positions"],
                wait=max((t-cut for t,msg in tail),default=0),filled_before=sum(r.minute<cut for r in later),
                filled_at_or_after=sum(r.minute>=cut for r in later),left=end["positions"].get(victim["code"],0),
                unlocked=not end["locked"],**risk)
