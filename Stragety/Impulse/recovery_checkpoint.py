"""Offline three-session benchmark evidence, part of the simulated journal. See V164.md."""
from copy import deepcopy
from order_guard import guard,number

POLICIES = ("confirmed","limited")


def check_quote(q,day,minute):
    fields = {"code","day","minute","reference","close"}
    if minute==30:
        fields.add("volume")
    guard(type(q) is dict and set(q)==fields,"invalid benchmark fields")
    guard(q["code"]=="510300" and q["day"]==day and type(q["minute"]) is int
          and q["minute"]==minute,"wrong benchmark snapshot")
    guard(all(number(q[k]) and q[k]>0 for k in fields & {"reference","close","volume"}),
          "invalid benchmark amount")
    guard(abs(q["close"]/q["reference"]-1)<.12,"review benchmark price")


def decision(data):
    records = data["closes"]
    guard(len(records)==3,"missing close")
    first = records[0]["close"]/data["anchor"]["close"]
    second = records[1]["close"]/records[1]["reference"]
    third = records[2]["close"]/records[2]["reference"]
    return first*(second*third)-1.>1e-12


def roll_evidence(previous,current,signal):
    guard(previous.get("stepped") and previous["sealed"],"need sealed minute journal")
    fresh = current["mode"]=="dip" and current["remaining"]==11
    fields = {"codes","date","targets","mode","remaining","version"}
    if fresh:
        fields.add("anchor")
    guard(set(signal)==fields,"unexpected signal fields")
    if current["mode"]!="dip":
        return
    if fresh:
        check_quote(signal["anchor"],current["day"],30)
        current["recovery"] = dict(anchor=deepcopy(signal["anchor"]),closes=[])
        return
    data = deepcopy(previous["recovery"])
    count = 11-current["remaining"]
    guard(len(data["closes"])==min(3,count),"missing close")
    if count<=3:
        guard(data["closes"][-1]["day"]==previous["day"],"stale benchmark")
    if count>=3:
        guard(data["confirmed"] is decision(data),"inconsistent decision")
    else:
        guard("confirmed" not in data,"early decision")
    current["recovery"] = data


def settle_evidence(state,data,stamp):
    guard(not state["halt"] and state["finished"],"unfinished or halted")
    if state["sealed"]:
        guard(state["seal_stamp"]==stamp,"conflicting close")
        return state
    updated = deepcopy(state)
    if state["mode"]=="dip" and state["remaining"]>=9:
        item = data.get("benchmark")
        check_quote(item,state["day"],240)
        evidence = updated["recovery"]
        records = evidence["closes"]
        guard(len(records)==11-state["remaining"] and "confirmed" not in evidence,"unexpected close")
        if not records:
            guard(item["day"]==evidence["anchor"]["day"] and
                  item["reference"]==evidence["anchor"]["reference"],"anchor mismatch")
        else:
            guard(records[-1]["day"]<item["day"],"out of order close")
        records.append(deepcopy(item))
        if len(records)==3:
            evidence["confirmed"] = decision(evidence)
    else:
        guard("benchmark" not in data,"unscheduled close")
    updated["seal_stamp"] = stamp
    return updated


def exposure(state):
    if state["mode"]!="dip":
        return 1.
    if state["remaining"]>=9:
        return .5
    data = state["recovery"]
    guard(data["confirmed"] is decision(data),"inconsistent decision")
    return 1. if data["confirmed"] else .5
