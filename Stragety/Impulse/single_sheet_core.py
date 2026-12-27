"""V233. Reconstruct only the 2026-12-28 preparation list. No quotes or order access."""
import csv
from hashlib import sha256
import json
from io import StringIO
from pathlib import Path
import numpy as np
from lead_order_core import lists
from main_data import ROOT
from order_guard import guard
from single_watch_core import build,ordered
from watch_queue_core import initial,prepare_day
from watch_review_core import order

DAY = "2026-12-28"
HERE = Path(__file__).resolve().parent
SEED = "eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
PLAN = "fb7f679cc33cdf5c7cc8874a6f76b173d9bc90ceb483edc89a0a484e0a096c84"


def load():
    plan = json.loads((HERE/"forward116.json").read_bytes())
    blob = json.dumps(plan,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    guard(sha256(blob).hexdigest()==PLAN and plan["days"][0]==DAY,"changed plan")
    raw = (ROOT/"v115/reconstruction.json").read_bytes()
    guard(sha256(raw).hexdigest()==plan["seed"]==SEED,"changed seed")
    snapshot = json.loads(raw)
    stock = (HERE/"original105.csv").read_bytes().replace(b"\r\n",b"\n")
    guard(sha256(stock).hexdigest()==plan["files"]["original105.csv"],"changed universe")
    names = {r["code"]:r["name"] for r in csv.DictReader(stock.decode("utf-8-sig").splitlines())}
    codes = ["510300"]+list(names)
    prior = snapshot["prior"]
    state = snapshot["state"]
    guard(len(names)==105 and snapshot["source"]=="retrospective" and codes==snapshot["codes"]==prior["codes"],
          "invalid snapshot")
    guard(state["date"]==prior["dates"][-1]=="2026-12-25" and not state["remaining"] and not state["targets"],
          "invalid opening state")
    inputs = dict(codes=codes,prior=prior,state=state,sessions=prior["dates"]+[DAY])
    return prior,names,prepare_day(inputs,initial(prior))


def sheet(prior,names):
    codes = prior["codes"]
    guard(list(names)==codes[1:] and len(names)==105 and codes[0]=="510300","unexpected names")
    guard(len(prior["dates"])==20 and prior["dates"]==sorted(set(prior["dates"])) and
          prior["dates"][0]=="2026-11-30" and prior["dates"][-1]=="2026-12-25","unexpected dates")
    last = lists(codes,prior["close"],prior["reference"],1)
    early = dict(codes=codes,close=prior["close"][:10],reference=prior["reference"][:10])
    first = order(early)
    ratios = np.asarray(early["close"])/np.asarray(early["reference"])
    score = np.std(np.log(ratios),axis=0,ddof=1)
    guard(first["dip"]==[codes[j+1] for j in np.argsort(-score[1:],kind="stable")] and
          first["jump"]==last["jump"] and last==order(prior),"unstable ranks")
    groups = build(first,last)
    rows = []
    for rank,c in enumerate(ordered(last),1):
        rows.append(dict(day=DAY,asof=prior["dates"][-1],rank=rank,code=c,name=names[c],
                         in_review=int(c in groups["equal"]),start=int(c in groups["start"]),
                         added=int(c in groups["equal"] and c not in groups["start"]),
                         dip=last["dip"].index(c)+1,jump=last["jump"].index(c)+1,
                         dip_at_start=first["dip"].index(c)+1))
    guard(len(groups["start"])==35 and len(groups["update"])==sum(t["in_review"] for t in rows),
          "wrong count")
    return rows


def encode(rows):
    output = StringIO()
    writer = csv.DictWriter(output,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def evaluate(rows,planned,report):
    guard(report["read_only"] is True and report["orders_allowed"] is False and report["seed"]==SEED,
          "invalid upstream")
    guard(planned["day"]==DAY and planned["asof"]=="2026-12-25" and planned["always"]==["510300"],
          "unexpected baseline")
    watch = [t["code"] for t in rows if t["in_review"]]
    outside = {}
    for bound in ("turnover","upper"):
        for mode in ("dip","jump"):
            queue = planned["queues"][bound][mode]["order"]
            ranks = [t["code"] for t in sorted(rows,key=lambda t:t[mode]) if t["code"] in queue]
            guard(ranks==queue,"review order changed")
            outside[bound+"_"+mode] = next((dict(code=c,rank=i) for i,c in enumerate(queue,1) if c not in watch),None)
    result = dict(read_only=True,orders_allowed=False,day=DAY,asof=planned["asof"],seed=SEED,
                  size=len(watch),review=watch,added=[t["code"] for t in rows if t["added"]],
                  first_outside=outside,signal_evaluated=False)
    if not report["history"]:
        guard(report["status"] in ("waiting","not_captured") and report["next_day"]==DAY and
              report["next_stage"]=="morning" and report["parent"]==PLAN and report["pending"]==planned,
              "unexpected pending observation")
        return dict(result,status=report["status"])
    first = report["history"][0]
    obs = first["observed"]
    guard(first["day"]==obs["day"]==DAY and first["prepared"]==planned and not obs["carried"],"wrong history")
    if obs["mode"]=="cash":
        guard(not obs["targets"] and not obs["checks"],"unexpected target")
        return dict(result,status="no_signal")
    channels = {q+"_"+b for q in ("minute","five") for b in ("turnover","upper")}
    guard(obs["mode"] in ("dip","jump") and len(obs["targets"])==len(set(obs["targets"]))==5
          and set(obs["checks"])==channels,
          "incomplete signal")
    missing = {}
    for key,trace in obs["checks"].items():
        bound = key.rsplit("_",1)[-1]
        queue = planned["queues"][bound][obs["mode"]]["order"]
        guard(trace and [s["code"] for s in trace]==queue[:len(trace)] and trace[-1]["status"]=="selected" and
              all(s["rank"]==i and s["status"] in ("price","move","selected") for i,s in enumerate(trace,1)) and
              [s["code"] for s in trace if s["status"]=="selected"]==obs["targets"],"trace changed")
        missing[key] = [s["code"] for s in trace if s["code"] not in watch]
    result.update(signal_evaluated=True,status="signal",mode=obs["mode"],
                  targets_outside=[c for c in obs["targets"] if c not in watch],prefix_outside=missing)
    return result
