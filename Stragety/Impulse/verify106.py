# 离线核对 python Stragety/Impulse/verify106.py。只读V104收盘及历史缓存，见 V106.md。
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
import numpy as np
from quotes94 import CODES,OUT,load,sources,validate_snapshot

CLOSE = OUT.parent/"v104/2026-12-21"
MORNING = OUT.parent/"v98/2026-12-21"
FINGERPRINT = "0c537170199e9b317d1f71731dcfd5a7e3a51103576c1878a785c7d1cf265f0e"


def read(p):
    return json.loads(p.read_bytes())


def audit():
    if not __debug__:
        raise RuntimeError("assertions required")
    validate_snapshot()
    raw = (CLOSE/"requests.jsonl").read_bytes()
    assert sha256(raw).hexdigest()=="9bf66271d8176ed66ac8d6bd4c1f6c5b3c097d8671212636568dbc6c41eb6856"
    records = [json.loads(s) for s in raw.splitlines()]
    expected = {f"{c}_{k}.json":sources(c)[k] for k in ("daily","cross","minute") for c in CODES}
    assert len(records)==318 and set(expected)=={r["name"] for r in records}
    for r in records:
        assert r["url"]==expected[r["name"]]
        assert sha256((CLOSE/r["name"]).read_bytes()).hexdigest()==r["sha256"]
        assert "2026-12-21T16:00"<r["start"]<=r["end"]<"2026-12-22T09:15"
    assert sha256((CLOSE/"next.json").read_bytes()).hexdigest()==FINGERPRINT
    data = read(CLOSE/"next.json")
    prior = data["prior"]
    outcome = read(MORNING/"result.json")
    assert sha256((MORNING/"result.json").read_bytes()).hexdigest()=="89a8fec1508f0982ca9168bef88893a1598ee6bbe8bcd186a8761170ff960639"
    assert data["state"]==outcome["minute"]["state"]==outcome["five"]["state"]
    assert data["codes"]==prior["codes"]==CODES and data["sessions"]==prior["dates"]+["2026-12-22"]
    dates = prior["dates"]
    assert len(dates)==20 and dates[-1]=="2026-12-21"
    revised = np.zeros((3,3),dtype=int)
    actions = 0
    gaps = []
    for j,c in enumerate(CODES):
        symbol = ("sh" if c[0] in "56" else "sz")+c
        daily = read(CLOSE/f"{c}_daily.json")["data"][symbol]["day"]
        cross = read(CLOSE/f"{c}_cross.json")
        assert [r[0] for r in daily[-20:]]==[r["day"] for r in cross[-20:]]==dates
        assert daily[-21:-1]==load(c,"daily")[-20:] and cross[-21:-1]==load(c,"cross")[-20:]
        morning = read(MORNING/f"{c}_minute.json")["data"][symbol]["data"][0]
        final = read(CLOSE/f"{c}_minute.json")["data"][symbol]["data"][0]
        assert final["date"]==morning["date"]=="20261221"
        assert final["data"][:31]==morning["data"][:31]
        for idx in range(30,33):
            first = morning["data"][idx].split()
            last = final["data"][idx].split()
            assert first[0]==last[0]==str(970+idx)
            revised[idx-30] += [Decimal(a)!=Decimal(b) for a,b in zip(first[1:],last[1:])]
        ticks = [r.split() for r in final["data"] if r[:4]<="1500" and r[:4]!="1300"]
        assert len(ticks)==241 and ticks[-1][0]=="1500" and ticks[30][0]=="1000"
        assert all(int(a[2])<=int(b[2]) and Decimal(a[3])<=Decimal(b[3]) for a,b in zip(ticks,ticks[1:]))
        for i,row in enumerate(daily[-20:]):
            other = cross[i-20]
            ref = Decimal(daily[i-21][2])
            if len(row)==7:
                ref -= Decimal(row[6]["fh_sh"])/10
                actions += 1
            assert float(ref)==prior["reference"][i][j]
            assert float(row[2])==float(other["close"])==prior["close"][i][j]
            vol = int(other["volume"])
            if i<19:
                bottom = (float(row[4])-.011)*max(0,vol-100)
                top = (float(row[3])+.011)*(vol+100)
            else:
                assert float(ticks[-1][1])==float(row[2]) and float(final["prec"])==float(ref)
                gaps.append(abs(vol-100*int(ticks[-1][2])))
                bottom = float(ticks[-1][3])
                top = bottom
            assert bottom==prior["turnover"][i][j] and top==prior["upper"][i][j]
    assert max(gaps)<=100
    elapsed = datetime.fromisoformat(max(r["end"] for r in records))-datetime.fromisoformat(min(r["start"] for r in records))
    print(len(records),elapsed,"actions",actions,"revisions",revised,"max volume gap",max(gaps))
    print("median floor",min(np.median(prior["turnover"],axis=0)[1:]))
    return data


if __name__=="__main__":
    audit()
