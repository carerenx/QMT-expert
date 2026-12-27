"""Transactional order rehearsal only. No broker calls or account access."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

from order_guard import guard,start,prepare,report,reconcile,active
from rejection_guard_core import REJECTION,rejected_keys
from receipt_deadline_core import OVERDUE,overdue_keys


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(payload):
    return hashlib.sha256(payload.encode()).hexdigest()


def initialize(path,*,calendar=None,universe=None,budget_policy=None,stepped=False,paired_history=None,clock_inputs=None,
               listing_policy=None,quote_age=2,**configuration):
    state = start(**configuration)
    config = None
    if calendar is not None or universe is not None:
        from session_guard import schedule
        config = encode(schedule(calendar,universe))
        guard(state["day"]==calendar[0],"not first session")
        guard((set(state["positions"])|set(state["targets"]))<=set(universe[1:]),"unknown symbol")
        state.update(claims={},sealed=False,schedule=digest(config))
    if budget_policy is not None:
        from recovery_checkpoint import POLICIES
        guard(config is not None and budget_policy in ("full","half","lots")+POLICIES,"invalid budget policy")
        guard(budget_policy not in POLICIES or stepped is True,"recovery requires minute journal")
        guard(not state["positions"] and not state["targets"],"start in cash")
        state.update(budget_policy=budget_policy,mode="cash",remaining=0)
    guard(type(stepped) is bool,"invalid execution mode")
    guard(type(quote_age) is int and quote_age in (2,3),"invalid quote age")
    if quote_age==3:
        guard(stepped,"quote age requires stepped account")
        state["quote_age"] = quote_age
    if stepped:
        from minute_checkpoint import begin
        guard(budget_policy is not None,"steps require budget policy")
        begin(state)
    if paired_history is not None:
        if listing_policy is None:
            listing_policy = "verified"
        guard(listing_policy in ("verified","legacy"),"invalid listing policy")
        state.update(listing_policy=listing_policy,locks={})
    elif listing_policy is not None:
        guard(listing_policy=="verified" and stepped and config is not None,"invalid listing policy")
        state.update(listing_policy=listing_policy,locks={})
    if clock_inputs is not None:
        from initial_clock_core import infer
        guard(stepped and budget_policy=="limited" and paired_history is not None,"need a paired journal")
        state.update(infer(universe,calendar[1],paired_history,clock_inputs))
    with Path(path).open("xb"):
        pass
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY,command TEXT NOT NULL,payload TEXT NOT NULL,checksum TEXT NOT NULL)")
        if config is not None:
            db.execute("CREATE TABLE schedule(data TEXT NOT NULL)")
            db.execute("INSERT INTO schedule VALUES(?)",(config,))
        if paired_history is not None:
            from paired_journal_core import bootstrap
            bootstrap(db,state,universe,paired_history)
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
    requests = []
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=15)) as db,db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        state = read(db)
        if command!="inspect":
            guard(state["halt"]!=REJECTION and not rejected_keys(state),REJECTION)
            guard(state["halt"]!=OVERDUE and not overdue_keys(state),OVERDUE)
        if state["day"]!=day and command=="report":
            state["halt"] = "out-of-session report"
            error = ValueError(state["halt"])
        elif state["day"]!=day:
            raise ValueError("wrong session")
        elif state.get("stepped") and command in ("budget","intent","report"):
            state["halt"] = "minute required"
            error = ValueError(state["halt"])
        elif command=="minute":
            from minute_checkpoint import advance
            guard(state.get("stepped"),"not a minute journal")
            config = db.execute("SELECT data FROM schedule").fetchone()[0]
            guard(digest(config)==state["schedule"],"calendar damaged")
            try:
                stamp = digest(encode(data))
                state,requests = advance(state,json.loads(config)["universe"],stamp,**data)
                created = bool(requests)
                if state["halt"] in (REJECTION,OVERDUE):
                    guard(not requests,"request after stop")
                    # Commit valid same-minute receipts and the stop before notifying the caller.
                    error = ValueError(state["halt"])
            except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
                state["halt"] = str(exc) or "invalid minute"
                error = exc
        elif command=="roll":
            from session_guard import open_next
            guard("schedule" in state,"single session")
            config = db.execute("SELECT data FROM schedule").fetchone()[0]
            guard(digest(config)==state["schedule"],"calendar damaged")
            try:
                settings = json.loads(config)
                transition = data
                if "paired" in state:
                    from paired_journal_core import derive,bind
                    signal,second = derive(db,state,settings,data)
                    transition = dict(signal=signal,actions=data["actions"],account=data["account"])
                current = open_next(state,settings,**transition)
                if "budget_policy" in state:
                    from budget_checkpoint import roll_policy
                    roll_policy(state,current,transition["signal"])
                if "paired" in state:
                    bind(state,current,data,second)
                if state.get("stepped"):
                    from minute_checkpoint import begin
                    if "quote_age" in state:
                        current["quote_age"] = state["quote_age"]
                    begin(current)
                current["schedule"] = state["schedule"]
                state = current
            except (ValueError,KeyError,TypeError,IndexError,ArithmeticError) as exc:
                state["halt"] = str(exc) or "invalid roll"
                error = exc
        elif command=="budget":
            from budget_checkpoint import pin_budget
            guard("budget_policy" in state,"journal has no budget policy")
            config = db.execute("SELECT data FROM schedule").fetchone()[0]
            guard(digest(config)==state["schedule"],"calendar damaged")
            try:
                stamp = digest(encode(data))
                state,created = pin_budget(state,json.loads(config)["universe"],stamp,**data)
            except (ValueError,KeyError,TypeError) as exc:
                state["halt"] = str(exc) or "invalid budget"
                error = exc
        elif command=="intent":
            guard(not state.get("sealed"),"session closed")
            if "budget_policy" in state and data.get("side")==1:
                guard("budget_stamp" in state and state["budget"] is not None,"need budget snapshot")
            created = prepare(state,**data)
        elif command=="report" and state.get("sealed"):
            state["halt"] = "report after close"
            error = ValueError(state["halt"])
        elif command=="report":
            try:
                report(state,**data)
            except (ValueError,TypeError) as exc:
                state["halt"] = str(exc)
                error = exc
        elif command in ("snapshot","seal"):
            try:
                snapshot = data
                candidate = state
                if command=="seal" and state.get("stepped"):
                    from recovery_checkpoint import POLICIES,settle_evidence
                    guard(state["finished"],"unfinished minutes")
                    if "paired" in state:
                        from paired_journal_core import closing as paired_close,store
                        config = db.execute("SELECT data FROM schedule").fetchone()[0]
                        guard(digest(config)==state["schedule"],"calendar damaged")
                        candidate,snapshot = paired_close(state,data,digest(encode(data)),json.loads(config)["universe"])
                    elif state["budget_policy"] in POLICIES:
                        candidate = settle_evidence(state,data,digest(encode(data)))
                        snapshot = {k:v for k,v in data.items() if k!="benchmark"}
                matched = reconcile(state,**snapshot)
                if matched and command=="seal":
                    if "paired" in state and not state["sealed"]:
                        candidate["paired"] = state["paired"][1:]+[store(db,data["bars"]["minute"])]
                    state = candidate
                    state["sealed"] = True
            except (ValueError,TypeError,KeyError,IndexError,ArithmeticError) as exc:
                state["halt"] = str(exc) or "invalid close"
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
    result = dict(created=created,matched=matched,unsettled=sorted(active(state)),state=state)
    if command=="minute":
        result["requests"] = requests
    return result
