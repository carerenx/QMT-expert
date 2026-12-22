# 离线验证 python Stragety/Impulse/verify110.py。只读12月22日原始快照，见 V110.md。
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from statistics import median
import pandas as pd
from paired_core import decide
from quotes94 import HERE,CODES,sources
from verify106 import audit,CLOSE

FOLDER = CLOSE.parents[1]/"v107/2026-12-22"
OUT = CLOSE.parents[1]/"v110"


def verify():
    if not __debug__:
        raise RuntimeError("assertions required")
    data = audit()
    assert data["state"]["date"]=="2026-12-21" and data["state"]["mode"]=="cash"
    assert data["sessions"][-1]=="2026-12-22"
    plan = json.loads((FOLDER/"plan.json").read_bytes())
    assert plan==json.loads((HERE/"forward107.json").read_bytes())
    for name,h in plan["files"].items():
        assert sha256((HERE/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==h
    raw = (FOLDER/"requests.jsonl").read_bytes()
    payload = (FOLDER/"result.json").read_bytes()
    assert sha256(raw).hexdigest()=="a49a1fb055ab65ae2181f27d1ec60c5c6cce477a63be5d7392c275f2a0beb7ed"
    assert sha256(payload).hexdigest()=="9ad32bcabc836b712e88269b16ac3c3007c9d5970460ecdd24ad2802d4c5eb3b"
    result = json.loads(payload)
    requests = [json.loads(x) for x in raw.splitlines()]
    expected = {f"{c}_{k}.json":sources(c)[k] for c in CODES for k in ("minute","five")}
    assert set(expected)=={x["name"] for x in requests} and len(requests)==212
    for r in requests:
        assert r["url"]==expected[r["name"]]
        assert "2026-12-22T10:02"<r["start"]<=r["end"]<=result["finished"]<"2026-12-22T10:05"
        assert sha256((FOLDER/r["name"]).read_bytes()).hexdigest()==r["sha256"]
    filtered = {}
    rows = []
    for i,c in enumerate(CODES):
        symbol = ("sh" if c[0] in "56" else "sz")+c
        minute = json.loads((FOLDER/f"{c}_minute.json").read_bytes())
        five = json.loads((FOLDER/f"{c}_five.json").read_bytes())
        day, = [x for x in minute["data"][symbol]["data"] if x["date"]=="20261222"]
        bar, = [x for x in five if x["day"]=="2026-12-22 10:00:00"]
        labels = [r.split()[0] for r in day["data"]]
        assert labels[29:33]==["0959","1000","1001","1002"]
        day["data"] = day["data"][:31]+["1001","1002"]
        filtered[c,"minute"] = dict(code=0,data={symbol:dict(data=[day])})
        filtered[c,"five"] = [bar]
        t = day["data"][30].split()
        ref = Decimal(day["prec"])
        assert ref==Decimal(str(data["prior"]["close"][-1][i]))
        px = Decimal(t[1])
        other = Decimal(bar["close"])
        vol = int(t[2])-int(day["data"][29].split()[2])
        floor = median(row[i] for row in data["prior"]["turnover"])
        def passes(price):
            return bool(i and floor>=1e8 and vol>0 and 3<price<90 and abs(price/ref-1)<Decimal(".093"))
        rows.append(dict(code=c,price=float(px),other=float(other),gap=float(abs(px-other)),lots=vol,
                         eligible=passes(px),second=passes(other),last=labels[-1]))
    replay = decide(data,lambda c,k:filtered[c,k])
    assert result==dict(replay,accepted=True,finished=result["finished"])
    assert replay["agreed"] and replay["state"]["mode"]=="cash" and not replay["state"]["targets"]
    frame = pd.DataFrame(rows)
    for k,col in (("minute","eligible"),("five","second")):
        assert frame[col].sum()==result["diagnostics"][k]["low"]["eligible"]
    assert frame.gap.eq(0).sum()==result["equal_prices"]
    assert all(3.92448<v<4.170725 for v in (frame.iloc[0].price,frame.iloc[0].other))
    print(min(r["start"] for r in requests),max(r["end"] for r in requests),result["finished"])
    print(frame.iloc[0].to_dict(),frame["last"].value_counts().to_dict())
    print("max",frame.gap.max(),10000*(frame.gap/frame.price).max(),"eligible differences",
          (frame.eligible!=frame.second).sum(),"min lots",frame.lots.min())
    OUT.mkdir(exist_ok=True)
    frame.to_csv(OUT/"checks.csv",index=False)


if __name__=="__main__":
    verify()
