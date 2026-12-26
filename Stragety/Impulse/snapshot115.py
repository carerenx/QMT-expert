# 离线核对 python Stragety/Impulse/snapshot115.py。追加 fetch 仅获取12月26日免费历史快照，见 V115.md。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from hashlib import sha256
import json
import sys
import urllib.request
from quotes94 import CODES,HERE,sources
from observation_core import require

OUT = HERE.parents[1]/"output/impulse/v115"
RAW = OUT/"raw"
JOBS = {f"{c}_{k}.json":u for c in CODES for k,u in sources(c).items()}


def fetch(name):
    now = datetime.now(timezone(timedelta(hours=8))).isoformat()
    require(now.startswith("2026-12-26"),"archive date")
    p = RAW/name
    if not p.exists():
        with urllib.request.urlopen(JOBS[name],timeout=12) as f:
            raw = f.read()
        require(bool(json.loads(raw)),"empty")
        with p.open("xb") as f:
            f.write(raw)
        p.with_suffix(".time").write_text(now,encoding="ascii")


def manifest():
    records = []
    for n,u in JOBS.items():
        p = RAW/n
        stamp = p.with_suffix(".time").read_text(encoding="ascii")
        require(stamp.startswith("2026-12-26"),"date")
        records.append(dict(name=n,url=u,start=stamp,sha256=sha256(p.read_bytes()).hexdigest()))
    return json.dumps(records,sort_keys=True).encode()


if __name__=="__main__":
    ledger = OUT/"manifest.json"
    if sys.argv[1:]==["fetch"]:
        require(not ledger.exists(),"frozen")
        RAW.mkdir(parents=True,exist_ok=True)
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(fetch,JOBS))
        with ledger.open("xb") as f:
            f.write(manifest())
    require(ledger.read_bytes()==manifest(),"changed")
    print(len(JOBS),sha256(manifest()).hexdigest())
