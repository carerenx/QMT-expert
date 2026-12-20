"""Transactional single-day rehearsal only. No broker calls or account access."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from order_guard import guard,start,prepare,report,reconcile,active


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(payload):
    return hashlib.sha256(payload.encode()).hexdigest()


def initialize(path,**configuration):
    state = start(**configuration)
    with Path(path).open("xb"):
        pass
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY,command TEXT NOT NULL,payload TEXT NOT NULL,checksum TEXT NOT NULL)")
        append(db,dict(init=configuration),state)


def append(db,command,state):
    payload = encode(state)
    raw = encode(command)
    db.execute("INSERT INTO events(command,payload,checksum) VALUES(?,?,?)",
               (raw,payload,digest(raw+"\n"+payload)))


def read(db):
    seq,raw,payload,checksum = db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    guard(seq==db.execute("SELECT count(*) FROM events").fetchone()[0],"event gap")
    guard(digest(raw+"\n"+payload)==checksum,"broken checkpoint")
    return json.loads(payload)


def apply(path,day,command,**data):
    """Store the intent before returning created. Unknown submissions cannot be retried."""
    error = None
    created = False
    matched = None
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=15)) as db,db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        state = read(db)
        guard(state["day"]==day,"wrong session")
        if command=="intent":
            created = prepare(state,**data)
        elif command=="report":
            try:
                report(state,**data)
            except (ValueError,TypeError) as exc:
                state["halt"] = str(exc)
                error = exc
        elif command=="snapshot":
            try:
                matched = reconcile(state,**data)
            except (ValueError,TypeError) as exc:
                state["halt"] = str(exc)
                error = exc
        elif command!="inspect":
            raise ValueError("unknown command")
        if command!="inspect":
            try:
                encode(data)
            except (ValueError,TypeError):
                state["halt"] = "malformed input"
                data = {"error":state["halt"]}
                error = ValueError(state["halt"])
            append(db,dict(command=command,day=day,args=data),state)
    if error:
        raise error
    return dict(created=created,matched=matched,unsettled=sorted(active(state)),state=state)
