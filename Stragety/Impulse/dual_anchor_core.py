"""Offline evidence comparison for the first three sessions. No execution. V176.md."""
from datetime import date
from decimal import Decimal,localcontext
from math import prod
from order_guard import guard
from recovery_checkpoint import check_quote,decision
from rolling_core import bounded

SOURCES = ("minute","five")


def evaluate(anchor,records):
    with localcontext() as ctx:
        ctx.prec = 80
        left = prod(Decimal(str(q["close"])) for q in records)
        right = Decimal(str(anchor["close"]))*prod(Decimal(str(q["reference"])) for q in records[1:])
        exact = left>right*Decimal("1.000000000001")
    result = decision(dict(anchor=anchor,closes=records))
    guard(result==exact,"rounding conflict")
    return exact


def check_pair(data,quotes,closes,calendar,through):
    guard(set(quotes)==set(closes)==set(SOURCES),"need both sources")
    guard(list(calendar)==sorted(set(calendar)),"bad calendar")
    day = data["sessions"][-1]
    guard(day in calendar and day>="2020-01-01","missing start")
    start = calendar.index(day)
    sessions = calendar[start:start+3]
    guard(len(sessions)==3 and sessions[-1]==through,"need third close")
    guard(all(date.fromisoformat(d).isoformat()==d for d in sessions),"invalid day")
    guard(start>=20 and list(calendar[start-20:start+1])==list(data["sessions"]),"wrong history")
    states = []
    anchors = {}
    for key in SOURCES:
        quote = quotes[key]
        obs = bounded(**data,quote=quote)
        states.extend(r["state"] for r in obs)
        anchors[key] = dict(code="510300",day=day,minute=30,close=float(quote["close"][0]),
                            volume=float(quote["volume"][0]),reference=float(quote["reference"][0]))
        check_quote(anchors[key],day,30)
    guard(all(s==states[0] for s in states),"signal conflict")
    guard(states[0]["mode"]=="dip" and states[0]["remaining"]==11 and
          len(states[0]["targets"])==5,"not a fresh dip")
    for key in SOURCES:
        records = closes[key]
        guard(len(records)==3,"need three closes")
        for d,q in zip(sessions,records,strict=True):
            check_quote(q,d,240)
        guard(anchors[key]["reference"]==records[0]["reference"],"anchor mismatch")
    guard(closes["minute"]==closes["five"],"close conflict")
    flags = {key:evaluate(anchors[key],closes[key]) for key in SOURCES}
    guard(flags["minute"]==flags["five"],"confirmation conflict")
    return dict(day=day,asof=through,minute=anchors["minute"]["close"],five=anchors["five"]["close"],
                confirmed=flags["minute"],targets=" ".join(states[0]["targets"]))
