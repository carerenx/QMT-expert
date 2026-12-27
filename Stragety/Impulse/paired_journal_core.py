"""Two-source observations bound to the offline journal transaction. V177.md."""
from datetime import date
import json
from dual_anchor_core import SOURCES,evaluate
from observation_core import series,VERSION
from order_guard import guard
from order_journal import digest,encode
from recovery_checkpoint import check_quote,settle_evidence
from rolling_core import bounded

COLUMNS = ("close","reference","turnover","upper")


def validate_bar(bar,day,codes):
    guard(type(bar) is dict and set(bar)=={"day","minute","codes",*COLUMNS},"wrong closing fields")
    guard(bar["codes"]==codes and bar["day"]==day and type(bar["minute"]) is int and
          bar["minute"]==240,"wrong closing session")
    for key in COLUMNS:
        series(bar[key],(len(codes),),key in ("close","reference"))
    guard(all(low<=high for low,high in zip(bar["turnover"],bar["upper"],strict=True)),"reversed bounds")


def store(db,bar):
    raw = encode(bar)
    db.execute("INSERT INTO paired_history(day,bar) VALUES(?,?)",(bar["day"],raw))
    return digest(raw)


def bootstrap(db,state,codes,history):
    guard(state.get("stepped") and state["budget_policy"]=="limited","need limited minute journal")
    guard(type(history) is list and len(history)==20,"need twenty closed sessions")
    dates = [bar["day"] for bar in history]
    guard(dates==sorted(set(dates)) and dates[-1]==state["day"],"wrong seed dates")
    db.execute("CREATE TABLE paired_history(day TEXT PRIMARY KEY, bar TEXT NOT NULL)")
    stamps = []
    for d,bar in zip(dates,history,strict=True):
        guard(date.fromisoformat(d).isoformat()==d and date.fromisoformat(d).weekday()<5
              and d>="2020-01-01","invalid seed date")
        validate_bar(bar,d,codes)
        stamps.append(store(db,bar))
    state.update(paired=stamps,sealed=True)


def history_at(db,previous,codes):
    saved = db.execute("SELECT day,bar FROM paired_history ORDER BY day DESC LIMIT 20").fetchall()[::-1]
    guard(len(saved)==20 and saved[-1][0]==previous["day"],"history is stale")
    guard([digest(raw) for day,raw in saved]==previous["paired"],"history changed")
    bars = [json.loads(raw) for day,raw in saved]
    guard([b["day"] for b in bars]==[day for day,raw in saved],"history date mismatch")
    return dict(codes=codes,dates=[b["day"] for b in bars],**{k:[b[k] for b in bars] for k in COLUMNS})


def derive(db,previous,config,data):
    guard(set(data)=={"account","actions","quotes"},"paired roll needs quotes, not a signal")
    guard(previous["sealed"] and not previous["halt"],"previous session unresolved")
    quotes = data["quotes"]
    guard(type(quotes) is dict and set(quotes)==set(SOURCES),"need both sources")
    calendar = config["calendar"]
    index = calendar.index(previous["day"])+1
    guard(index<len(calendar),"end of calendar")
    day = calendar[index]
    codes = config["universe"]
    prior = history_at(db,previous,codes)
    state = dict(codes=codes,date=previous["day"],version=VERSION,targets=previous["targets"],
                 remaining=previous["remaining"],mode=previous["mode"])
    signal,anchors = agree(prior,state,quotes,day)
    if previous.get("standby",0)>0:
        guard(not previous["positions"] and not previous["targets"] and not previous["claims"]
              and previous["remaining"]==0 and previous["mode"]=="cash","not an empty account")
        signal = dict(state,date=day)
    if signal["mode"]=="dip" and signal["remaining"]==11:
        signal["anchor"] = anchors["minute"]
    return signal,anchors["five"]


def agree(prior,state,quotes,day):
    guard(type(quotes) is dict and set(quotes)==set(SOURCES),"need both sources")
    codes = state["codes"]
    states = []
    anchors = {}
    for key in SOURCES:
        q = quotes[key]
        guard(type(q) is dict and set(q)=={"codes","complete","time","bar_times","close","volume","reference"},
              "wrong quote fields")
        obs = bounded(codes,prior["dates"]+[day],prior,state,q)
        states.extend(result["state"] for result in obs)
        anchors[key] = dict(code="510300",day=day,minute=30,close=q["close"][0],
                            volume=q["volume"][0],reference=q["reference"][0])
        check_quote(anchors[key],day,30)
    guard(quotes["minute"]["reference"]==quotes["five"]["reference"],"reference conflict")
    guard(all(s==states[0] for s in states),"signal conflict")
    return states[0].copy(),anchors


def bind(previous,current,data,second):
    current.update(paired=previous["paired"],morning_reference=data["quotes"]["minute"]["reference"])
    if "standby" in previous:
        current["standby"] = max(previous["standby"]-1,0)
        current["clock_record"] = previous["clock_record"]
    if current["mode"]=="dip":
        records = current["recovery"]
        if current["remaining"]==11:
            records["second_anchor"] = second
        verify_pair(records)


def verify_pair(records):
    first = records["anchor"]
    second = records["second_anchor"]
    check_quote(second,first["day"],30)
    guard(first["reference"]==second["reference"],"anchor mismatch")
    if len(records["closes"])==3:
        for anchor in (first,second):
            guard(evaluate(anchor,records["closes"])==records["confirmed"],"confirmation conflict")
    else:
        guard("confirmed" not in records,"early decision")


def closing(state,data,stamp,codes):
    guard(set(data)=={"cash","positions","sellable","open_keys","bars"},"paired seal needs both bars")
    guard("morning_reference" in state,"seed already closed")
    bars = data["bars"]
    guard(type(bars) is dict and set(bars)==set(SOURCES),"need both closes")
    bar = bars["minute"]
    for key in SOURCES:
        validate_bar(bars[key],state["day"],codes)
    guard(bar==bars["five"],"close conflict")
    guard(bar["reference"]==state["morning_reference"],"reference changed")
    evidence = {}
    if state["mode"]=="dip" and state["remaining"]>=9:
        evidence["benchmark"] = dict(day=state["day"],minute=240,code="510300",
                                     reference=bar["reference"][0],close=bar["close"][0])
    candidate = settle_evidence(state,evidence,stamp)
    if state["mode"]=="dip":
        verify_pair(candidate["recovery"])
    return candidate,{k:v for k,v in data.items() if k!="bars"}
