# 离线核验 python Stragety/Impulse/verify112.py。仅使用原采样，不补采，见 V112.md。
from decimal import Decimal
from hashlib import sha256
import json
from close_chain import read,ticks
from quotes94 import CODES
from verify106 import CLOSE
from verify110 import FOLDER

DAY = "2026-12-22"
OUT = CLOSE.parents[1]/"v111"/DAY/"close"


def verify():
    if not __debug__:
        raise RuntimeError("assertions required")
    raw = (OUT/"record.json").read_bytes()
    assert sha256(raw).hexdigest()=="c41a50ebabc6cb850270864c42042281ed9897b5778ff34b3668b2911d63ac89"
    r = json.loads(raw)
    ledger = (OUT/"requests.jsonl").read_bytes()
    assert sha256(ledger).hexdigest()==r["manifest"]=="13e9d081e7f0755c9f1bc96b99bb9b04bc65016b307f5b390e4cae4d9700075e"
    requests = [json.loads(line) for line in ledger.splitlines()]
    assert len(requests)==len({row["name"] for row in requests})==318
    for row in requests:
        assert sha256((OUT/row["name"]).read_bytes()).hexdigest()==row["sha256"]
    prior = r["payload"]["prior"]
    before = json.loads((CLOSE/"next.json").read_bytes())["prior"]
    assert r["payload"]["state"]==json.loads((FOLDER/"result.json").read_bytes())["state"]
    assert prior["dates"]==before["dates"][1:]+[DAY]
    for k in ("close","reference","turnover","upper"):
        assert prior[k][:-1]==before[k][1:]
    changed = []
    for j,c in enumerate(CODES):
        old = read(CLOSE,c,"daily")[-20:]
        latest = read(OUT,c,"daily")[-21:]
        for a,b in zip(old,latest[:-1],strict=True):
            assert a[0]==b[0] and a[6:]==b[6:]
            assert list(map(Decimal,a[1:6]))==list(map(Decimal,b[1:6]))
            if a!=b:
                changed.append((c,a[0]))
        assert read(CLOSE,c,"cross")[-20:]==read(OUT,c,"cross")[-21:-1]
        assert prior["close"][-1][j]==float(latest[-1][2])
        assert prior["reference"][-1][j]==before["close"][-1][j]
        actual = ticks(OUT,c,DAY)["data"]
        assert actual[:31]==ticks(FOLDER,c,DAY)["data"][:31]
        last, = [x for x in actual if x.startswith("1500 ")]
        assert prior["upper"][-1][j]==prior["turnover"][-1][j]==float(last.split()[3])
    assert changed==[(c,"2026-12-21") for c in CODES]
    print("format only",len(changed),"revisions",r["payload"]["revisions"])
    print(min(x["start"] for x in requests),max(x["end"] for x in requests),r["finished"])


if __name__=="__main__":
    verify()
