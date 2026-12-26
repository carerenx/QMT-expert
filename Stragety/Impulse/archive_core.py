"""Frozen December observation input and response checks. See V120.md."""
from datetime import datetime
from hashlib import sha256
import json
import numpy as np
from check94 import bound
from observation_core import VERSION
from quotes94 import HERE,CODES,load,sources
from verify106 import MORNING,CLOSE,read
from verify110 import FOLDER

ROOT = CLOSE.parents[1]
LOCKS = {
    MORNING:"4bed395b18125c14383a57c150f515a5fb439ff289629a2dd177d361db5761f7",
    CLOSE:"9bf66271d8176ed66ac8d6bd4c1f6c5b3c097d8671212636568dbc6c41eb6856",
    FOLDER:"a49a1fb055ab65ae2181f27d1ec60c5c6cce477a63be5d7392c275f2a0beb7ed",
    ROOT/"v111/2026-12-22/close":"13e9d081e7f0755c9f1bc96b99bb9b04bc65016b307f5b390e4cae4d9700075e"
}


def first():
    day = "2026-12-21"
    days = [x[0] for x in load("510300","daily") if x[0]<day][-21:]
    arrays = [bound(c,days) for c in CODES]
    prior = dict(codes=CODES,dates=days[1:])
    for i,k in enumerate(("reference","close","turnover")):
        prior[k] = np.asarray([a[i] for a in arrays]).T.tolist()
    state = dict(date=days[-1],codes=CODES,mode="cash",targets=[],remaining=0,version=VERSION)
    data = dict(prior=prior,state=state,codes=CODES,sessions=days[1:]+[day])
    assert sha256(json.dumps(data,sort_keys=True,allow_nan=False).encode()).hexdigest()==read(HERE/"forward98.json")["inputs"]
    prior["upper"] = prior["turnover"]
    return data


def timings(folder):
    raw = (folder/"requests.jsonl").read_bytes()
    assert sha256(raw).hexdigest()==LOCKS[folder]
    rows = [json.loads(x) for x in raw.splitlines()]
    kinds = ("minute","five") if folder in (MORNING,FOLDER) else ("daily","cross","minute")
    assert [r["name"] for r in rows]==[f"{c}_{k}.json" for c in CODES for k in kinds]
    cost = {}
    starts = []
    ends = []
    for r in rows:
        code = r["name"][:6]
        kind = r["name"][7:-5]
        assert r["url"]==sources(code)[kind]
        assert sha256((folder/r["name"]).read_bytes()).hexdigest()==r["sha256"]
        a = datetime.fromisoformat(r["start"])
        b = datetime.fromisoformat(r["end"])
        assert a<b and a.date()==b.date()
        starts.append(a)
        ends.append(b)
        cost[code,kind] = (b-a).total_seconds()
    print(folder.relative_to(ROOT),len(cost),"span",(max(ends)-min(starts)).total_seconds(),
          "peak",max(sum(a<=t<b for a,b in zip(starts,ends)) for t in starts),
          "max",max(cost.values()))
    print("slowest",max(cost,key=cost.get))
    return cost
