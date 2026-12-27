"""V224, branch from original simulated minutes. No database writes or orders."""
from contextlib import closing
from copy import deepcopy
import json
import sqlite3
from journal_replay_core import quote
from minute_checkpoint import advance
from order_guard import active
from order_journal import digest,encode


def first_batches(path):
    seen = set()
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        for n,row in enumerate(db.execute("SELECT * FROM events ORDER BY seq"),1):
            seq,raw,payload,checksum = row
            assert n==seq and digest(raw+"\n"+payload)==checksum
            command = json.loads(raw)
            if command.get("command")!="minute":
                continue
            state = json.loads(payload)
            t = state["minute"]
            orders = state["orders"]
            keys = [k for k in orders if k.startswith(str(t)+"/")]
            if not keys:
                continue
            assert state["day"]==command["day"] and t==command["args"]["minute"]
            side = orders[keys[0]]["side"]
            pair = (state["day"],side)
            if pair in seen:
                continue
            seen.add(pair)
            assert set(active(state))==set(keys) and all(orders[k]["side"]==side for k in keys)
            assert state["paired"] and not state["halt"] and not state["finished"]
            yield state


def branch(m,state,rule,terminal):
    assert terminal in ("rejected","canceled")
    state = deepcopy(state)
    day = state["day"]
    i = m.days.get_loc(day)
    start = state["minute"]
    opening = active(state)
    side = next(iter(opening.values()))["side"]
    names = sorted(set(state["opening"])|set(state["targets"]))
    initial = {o["code"] for o in opening.values()}
    assert len(initial)==len(opening) and all(o["filled"]==0 for o in opening.values())
    before = encode([state["cash"],state["positions"],state["sellable"],state["fills"]])
    counts = {}
    same = []
    other = []
    pending = list(opening)
    while not state["finished"] and not state["halt"]:
        t = state["minute"]+1
        assert t<=111
        messages = [dict(day=day,args=[k,terminal,0]) for k in pending]
        args = dict(minute=t,reports=messages,quotes={c:quote(m,i,t,c) for c in names})
        state,requests = advance(state,m.codes,digest(encode(args)),**args)
        assert encode([state["cash"],state["positions"],state["sellable"],state["fills"]])==before
        pending = []
        for request in requests:
            key,code,direction,qty,limit = request
            assert qty>0 and limit>0 and key not in opening and direction==side
            pending.append(key)
            if code in initial:
                same.append(t-start)
                counts[code] = counts.get(code,0)+1
            else:
                other.append(code)
        assert set(pending)==set(active(state))
    assert not pending and not active(state)
    return dict(pool=m.pool,rule=rule,day=day,mode=state["mode"],side=side,first=start,count=len(initial),
                terminal=terminal,retry=bool(same),repeat=len(same),first_gap=min(same,default=0),
                distinct=len(counts),most=max(counts.values(),default=0),other=len(other),halt=bool(state["halt"]),
                last=state["minute"],codes=" ".join(sorted(initial)),repeated=" ".join(sorted(counts)))
