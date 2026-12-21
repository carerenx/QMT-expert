"""Read-only paired price observation. No data after 10:00 except time labels."""
import numpy as np
from observation_core import require
from rolling_core import bounded


def parse_pair(code,day,minute,five):
    symbol = ("sh" if code[0] in "56" else "sz")+code
    require(minute["code"]==0,"source error")
    records = [d for d in minute["data"][symbol]["data"] if d["date"]==day.replace("-","")]
    require(len(records)==1,"missing or duplicate date")
    record = records[0]
    rows = record["data"]
    labels = [r.split()[0] for r in rows]
    expected = [str(i).zfill(4) for i in range(930,960)]+["1000","1001","1002"]
    require(labels[:33]==expected and labels==sorted(set(labels)),"need ordered data through 10:02 label")
    ticks = [r.split() for r in rows[:31]]
    require(all(int(x[2])>=0 and np.isfinite(float(x[3])) and float(x[3])>=0 for x in ticks),"invalid counters")
    require(all(int(x[2])<=int(y[2]) and float(x[3])<=float(y[3]) for x,y in zip(ticks,ticks[1:])),"counter reversal")
    vol = 100*(int(ticks[-1][2])-int(ticks[-2][2]))
    price = float(ticks[-1][1])
    matches = [r for r in five if r["day"]==day+" 10:00:00"]
    require(len(matches)==1 and int(matches[0]["volume"])>0,"invalid five-minute bar")
    bar = matches[0]
    other = float(bar["close"])
    require(all(0<float(bar["low"])<=p<=float(bar["high"])<np.inf for p in (price,other)),"price discrepancy")
    return float(record["prec"]),vol,price,other


def decide(data,read):
    day = data["sessions"][-1]
    codes = data["codes"]
    values = np.asarray([parse_pair(c,day,read(c,"minute"),read(c,"five")) for c in codes]).T
    require(np.array_equal(values[0],data["prior"]["close"][-1]),"review reference price")
    stamp = day+"T10:00:00+08:00"
    diagnostics = {}
    states = []
    for i,kind in enumerate(("minute","five"),2):
        quote = dict(codes=codes,complete=True,time=stamp,bar_times=[stamp]*len(codes),
                     reference=values[0],volume=values[1],close=values[i])
        low,high = bounded(**data,quote=quote)
        diagnostics[kind] = dict(low=low,high=high)
        states.extend([low["state"],high["state"]])
    agreed = all(s==states[0] for s in states)
    return dict(agreed=agreed,state=states[0] if agreed else None,
                equal_prices=int((values[2]==values[3]).sum()),diagnostics=diagnostics)
