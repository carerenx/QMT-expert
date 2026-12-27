"""Single lost terminal or trade from an otherwise normal historical paper session. V228.md."""
from contextlib import closing
import json
import sqlite3
from journal_replay_core import quote
from minute_checkpoint import advance
from order_guard import active
from order_journal import digest,encode
from single_rejection_core import inventory,check_balance


def checkpoints(path):
    previous = None
    seen = {}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for n,row in enumerate(db.execute("SELECT * FROM events ORDER BY seq"),1):
            seq,raw,payload,checksum = row
            assert seq==n and digest(raw+"\n"+payload)==checksum
            cmd = json.loads(raw)
            if cmd.get("command")=="minute":
                data = cmd["args"]
                pair = (cmd["day"],data["minute"])
                if pair in seen:
                    assert seen[pair]==checksum
                else:
                    seen[pair] = checksum
                    if data["reports"]:
                        assert previous["day"]==cmd["day"] and previous["minute"]+1==data["minute"]
                        for item in data["reports"]:
                            if item["args"][1]!="cancel_requested":
                                assert item["args"][1] in ("canceled","filled","trade")
                                yield previous,item
            previous = json.loads(payload)


def snapshot(initial,state,trades,first,cut,missing):
    day = state["day"]
    legs = []
    omitted = []
    later = []
    for key in state["orders"]:
        for leg in trades[day,key]:
            if leg.detail<first:
                continue
            if key==missing[0] and missing[1]=="trade" and missing[3]==key+"/"+str(leg.minute):
                omitted.append(leg)
            elif leg.detail<=cut:
                legs.append(leg)
            else:
                later.append(leg)
    assert len(omitted)==int(missing[1]=="trade")
    current = inventory(initial,legs)
    check_balance(state,current)
    final = inventory(initial,legs+omitted+later)
    return current,final,omitted


def missing_case(m,rule,initial,item,evidence,verify_stop=None):
    ticks,orders,trades = evidence
    day = initial["day"]
    args = item["args"]
    key = args[0]
    first = initial["minute"]+1
    issued = int(key.split("/")[0])
    cut = issued+12
    assert issued<first<=cut<=111 and key in active(initial)
    target = initial["orders"][key]
    assert orders[day,key]==tuple(target[f] for f in ("code","side","qty","limit"))
    i = m.days.get_loc(day)
    names = sorted(set(initial["opening"])|set(initial["targets"]))
    state = initial
    earlier = 0
    subsequent = 0
    removed = 0
    late = 0
    receipts = 0
    for t in range(first,max(99,cut)+1):
        data = ticks[day].get(t)
        messages = []
        if data:
            for msg in data["reports"]:
                if msg==item:
                    assert t==first
                    removed += 1
                elif msg["args"][0] in state["orders"]:
                    messages.append(msg)
        packet = dict(minute=t,reports=messages,quotes={c:quote(m,i,t,c) for c in names})
        if data:
            assert packet["quotes"]==data["quotes"]
        previous = state
        state,requests = advance(previous,m.codes,digest(encode(packet)),**packet)
        assert key in active(state) and not state["finished"]
        for request in requests:
            assert request[1]!=target["code"] and orders[day,request[0]]==tuple(request[1:])
        earlier += len(requests) if t<cut else 0
        subsequent += len(requests) if t>=cut else 0
        if t==cut:
            current,final,omitted = snapshot(initial,state,trades,first,cut,args)
            pending = len(active(state))
            stopped = bool(state["halt"])
            final_seen = state["orders"][key]["final"] is not None
            gap = state["orders"][key]["qty"]-state["orders"][key]["filled"]
            if verify_stop is not None:
                assert stopped and not requests
                tail = [msg for when,group in ticks[day].items() if when>cut for msg in group["reports"]
                        if msg["args"][0] in state["orders"]]
                verify_stop(m.codes,previous,packet,state,item,tail,final)
                receipts = len(tail)
            if stopped:
                break
        else:
            assert not state["halt"]
    assert removed==1 and (final_seen==(args[1]=="trade"))
    late = sum(leg.price*leg.qty+leg.fee for leg in omitted)
    return dict(pool=m.pool,rule=rule,day=day,side=target["side"],mode=initial["mode"],key=key,
                kind=args[1],trade_id=args[3] if args[1]=="trade" else "",issued=issued,first=first,cut=cut,
                gap=gap,pending=pending,halt=stopped,earlier=earlier,after=subsequent,
                missing_cost=late,cash_move=final["cash"]-current["cash"],receipts=receipts)
