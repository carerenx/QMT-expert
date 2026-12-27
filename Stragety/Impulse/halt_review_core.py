"""Detached review of halted simulation minutes. Never write or unlock. V188.md and V225.md."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from minute_checkpoint import advance
from order_guard import active,guard,reconcile,report
from order_journal import digest,encode

PREFIX = "minute reference conflict "


def failed(previous,codes,command,reason):
    guard(type(reason) is str and reason.startswith(PREFIX),"not a reference failure")
    guard(command.keys()=={"command","day","args"} and command["command"]=="minute"
          and command["day"]==previous["day"],"wrong command")
    guard("paired" in previous and previous["stepped"] and not previous["halt"],"bad checkpoint")
    data = command["args"]
    guard(data.keys()=={"minute","quotes","reports"} and data["minute"]==previous["minute"]+1,"wrong minute")
    try:
        advance(previous,codes,digest(encode(data)),**data)
    except ValueError as exc:
        guard(str(exc)==reason,"different failure")
    else:
        raise ValueError("minute was not rejected")
    return digest(encode([previous,command,reason]))


def replay(previous,command,incident,supplement=None):
    """Validate the stop before entry. Only replay receipts for previously existing orders."""
    state = deepcopy(previous)
    day = state["day"]
    todo = command["args"]["reports"].copy()
    snapshot = None
    if supplement is not None:
        guard(type(supplement) is dict and set(supplement)=={"incident","day","reports","snapshot"}
              and supplement["incident"]==incident and supplement["day"]==day,"wrong evidence")
        guard(type(supplement["reports"]) is list,"malformed reports")
        todo.extend(supplement["reports"])
        snapshot = supplement["snapshot"]
        guard(type(snapshot) is dict and set(snapshot)=={"cash","positions","sellable","open_keys"},"bad snapshot")
    lengths = {"trade":6,"filled":3,"canceled":3,"rejected":3,"cancel_requested":2,"cancel_failed":2}
    for item in todo:
        guard(type(item) is dict and set(item)=={"day","args"} and item["day"]==day,"wrong report day")
        args = item["args"]
        guard(type(args) in (list,tuple) and len(args)>=2 and type(args[0]) is str and type(args[1]) is str
              and lengths.get(args[1])==len(args),"bad callback")
        report(state,*args)
    pending = sorted(active(state))
    status = "pending" if pending else "no_snapshot"
    if snapshot is not None and not pending:
        status = "matched" if reconcile(deepcopy(state),**snapshot) else "mismatch"
    return dict(incident=incident,day=day,minute=command["args"]["minute"],locked=True,status=status,
                cash=state["cash"],positions=state["positions"],sellable=state["sellable"],pending=pending,
                fills=state["fills"],terminal={k:v["final"] for k,v in state["orders"].items()})


def verified_tail(path,day):
    """Verify sequence, checksums, calendar binding and day in one read-only transaction."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        settings = db.execute("SELECT data FROM schedule").fetchall()
        guard(len(settings)==1,"ambiguous schedule")
        config = settings[0][0]
        tail = []
        for i,row in enumerate(db.execute("SELECT seq,command,payload,checksum FROM events ORDER BY seq"),1):
            seq,raw,payload,checksum = row
            guard(seq==i and digest(raw+"\n"+payload)==checksum,"damaged history")
            tail = tail[-1:]+[(raw,payload)]
    guard(len(tail)==2,"missing previous event")
    previous = json.loads(tail[0][1])
    command = json.loads(tail[1][0])
    stopped = json.loads(tail[1][1])
    guard(stopped["day"]==day and digest(config)==previous["schedule"],"wrong day or schedule")
    return previous,command,stopped,json.loads(config)["universe"]


def inspect(path,day,supplement=None):
    """Only the most recent event may be the failed command."""
    previous,command,stopped,codes = verified_tail(path,day)
    reason = stopped["halt"]
    guard(encode(dict(previous,halt=reason))==encode(stopped),"account changed")
    incident = failed(previous,codes,command,reason)
    return replay(previous,command,incident,supplement)
