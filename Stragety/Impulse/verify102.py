# 离线检查 python Stragety/Impulse/verify102.py。只读V98原样本，见 V102.md，无交易。
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import tempfile
import pandas as pd
from Impulse_v98_forward import DAY, CODES, KINDS, OUT, PLAN, build, digest, evaluate, fingerprint, in_window, sources

FOLDER = OUT/DAY
REPORT = OUT.parent/"v102"


def audit():
    if not __debug__:
        raise RuntimeError("assertions required")
    data = build(DAY)
    assert fingerprint(data)==json.loads(PLAN.read_bytes())==json.loads((FOLDER/"plan.json").read_bytes())
    raw = (FOLDER/"requests.jsonl").read_bytes()
    assert digest(raw)=="4bed395b18125c14383a57c150f515a5fb439ff289629a2dd177d361db5761f7"
    assert digest((FOLDER/"result.json").read_bytes())=="89a8fec1508f0982ca9168bef88893a1598ee6bbe8bcd186a8761170ff960639"
    requests = [json.loads(s) for s in raw.splitlines()]
    expected = {f"{c}_{k}.json":sources(c)[k] for c in CODES for k in KINDS}
    assert len(requests)==len(expected)==212 and set(expected)=={r["name"] for r in requests}
    result = json.loads((FOLDER/"result.json").read_bytes())
    finished = datetime.fromisoformat(result["finished"])
    assert in_window(finished) and result["agreed"]
    for r in requests:
        start = datetime.fromisoformat(r["start"])
        end = datetime.fromisoformat(r["end"])
        assert in_window(start) and in_window(end) and start<=end<=finished
        assert expected[r["name"]]==r["url"]
        assert digest((FOLDER/r["name"]).read_bytes())==r["sha256"]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for i,c in enumerate(CODES):
            t = f"{c}_minute.json"
            s = f"{c}_five.json"
            payload = json.loads((FOLDER/t).read_bytes())
            symbol = ("sh" if c.startswith(("5","6")) else "sz")+c
            item = payload["data"][symbol]
            day, = [d for d in item["data"] if d["date"]=="20261221"]
            ticks = [x.split() for x in day["data"]]
            assert len({x[0] for x in ticks})==len(ticks)
            values = {x[0]:x for x in ticks}
            vol = int(values["1000"][2])-int(values["0959"][2])
            assert vol>=0
            px = Decimal(values["1000"][1])
            ref = Decimal(day["prec"])
            assert ref==Decimal(str(data["prior"]["close"][-1][i]))
            bars = json.loads((FOLDER/s).read_bytes())
            bar, = [b for b in bars if b["day"]==DAY+" 10:00:00"]
            other = Decimal(bar["close"])
            assert Decimal(bar["low"])<=px<=Decimal(bar["high"])
            def valid(price):
                return bool(i and vol>0 and 3<price<90 and abs(price/ref-1)<Decimal(".093"))
            rows.append(dict(code=c,price=float(px),other=float(other),vol=vol,gap=float(abs(px-other)),
                             eligible=valid(px),eligible2=valid(other),last=ticks[-1][0],five=bars[-1]["day"]))
            # Strip all later price/volume fields. Preserve the mandatory next time marker alone.
            day["data"] = [r for r in day["data"] if r.split()[0]<="1000"]+["1001"]
            item["data"] = [day]
            (Path(tmp)/t).write_text(json.dumps(payload),encoding="utf8")
            (Path(tmp)/s).write_text(json.dumps([bar]),encoding="utf8")
        assert evaluate(data,Path(tmp))=={k:v for k,v in result.items() if k!="finished"}
    frame = pd.DataFrame(rows)
    assert frame.gap.eq(0).sum()==result["equal_prices"]
    for k,col in zip(KINDS,["eligible","eligible2"]):
        assert frame[col].sum()==result[k]["eligible"]
        assert result[k]["state"]["mode"]=="cash" and not result[k]["state"]["targets"]
    assert frame.iloc[0].price==frame.iloc[0].other==4.083
    assert 3.90048<frame.iloc[0].price<4.172775
    print(frame.groupby(["last","five"]).size())
    print(frame.gap.max(),frame.vol.min(),(frame.eligible!=frame.eligible2).sum())
    print("max relative gap bps",10000*(frame.gap/frame.price).max())
    print(min(r["start"] for r in requests),max(r["end"] for r in requests),finished)
    print(digest(raw),digest((FOLDER/"result.json").read_bytes()))
    REPORT.mkdir(exist_ok=True)
    frame.to_csv(REPORT/"checks.csv",index=False)


if __name__=="__main__":
    audit()
