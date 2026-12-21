# 离线检查 python Stragety/Impulse/Impulse_v107_next.py。22日盘中只读追加 capture，事后复核追加 verify。见 V107.md。
# 10点510300十日跌超4%优先选高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# 股价3至90元，有量，涨跌绝对值低于9.3%，20日成交额中位至少1亿。双源和上下界一致才接续。无交易。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
import urllib.request
from observation_core import require
from paired_core import decide
from quotes94 import CODES,HERE,sources
from verify106 import audit,FINGERPRINT,CLOSE

DAY = "2026-12-22"
OUT = CLOSE.parents[1]/"v107"/DAY
PLAN = HERE/"forward107.json"
ZONE = timezone(timedelta(hours=8))
JOBS = {f"{c}_{k}.json":sources(c)[k] for c in CODES for k in ("minute","five")}


def now():
    return datetime.now(ZONE)


def window(t):
    return t.utcoffset()==timedelta(hours=8) and t.date().isoformat()==DAY and t.hour==10 and 2<=t.minute<5


def fingerprint():
    files = [Path(__file__).name,"verify106.py","quotes94.py","observation_core.py","rolling_core.py",
             "paired_core.py","original105.csv"]
    return dict(day=DAY,window="[10:02,10:05) UTC+08",input=FINGERPRINT,
                files={f:sha256((HERE/f).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for f in files})


def fetch(name):
    start = now()
    require(window(start),"outside window")
    with urllib.request.urlopen(JOBS[name],timeout=10) as response:
        body = response.read()
    end = now()
    with (OUT/name).open("xb") as f:
        f.write(body)
    return dict(name=name,url=JOBS[name],start=start.isoformat(),end=end.isoformat(),sha256=sha256(body).hexdigest())


def capture():
    require(window(now()),"outside window")
    OUT.mkdir(parents=True,exist_ok=False)
    (OUT/"plan.json").write_bytes(PLAN.read_bytes())
    with ThreadPoolExecutor(3) as pool:
        futures = {name:pool.submit(fetch,name) for name in JOBS}
        with (OUT/"requests.jsonl").open("x",encoding="utf8") as f:
            for name,future in futures.items():
                try:
                    record = future.result()
                except Exception as exc:
                    record = dict(name=name,error=str(exc))
                print(json.dumps(record),file=f,flush=True)


def evaluate(data):
    require((OUT/"plan.json").read_bytes()==PLAN.read_bytes(),"plan mismatch")
    records = [json.loads(line) for line in (OUT/"requests.jsonl").read_bytes().splitlines()]
    require([r["name"] for r in records]==list(JOBS),"manifest mismatch")
    raw = {}
    latest = ""
    for r in records:
        name = r["name"]
        require("error" not in r and r["url"]==JOBS[name],"source failure "+name)
        require(r["start"]<=r["end"] and all(window(datetime.fromisoformat(r[k])) for k in ("start","end")),"late")
        body = (OUT/name).read_bytes()
        require(sha256(body).hexdigest()==r["sha256"],"changed snapshot")
        raw[name] = json.loads(body)
        latest = max(latest,r["end"])
    result = decide(data,lambda c,k:raw[f"{c}_{k}.json"])
    return result,latest


def run(action):
    require(fingerprint()==json.loads(PLAN.read_bytes()),"freeze mismatch")
    data = audit()
    require(data["sessions"][-1]==DAY and data["codes"]==CODES,"wrong input")
    if action=="check":
        print("frozen",DAY,OUT,"in window",window(now()))
        return
    require(action in ("capture","verify"),"bad action")
    if action=="capture":
        capture()
    result,latest = evaluate(data)
    target = OUT/"result.json"
    if action=="capture":
        result["finished"] = now().isoformat()
        result["accepted"] = result["agreed"] and window(datetime.fromisoformat(result["finished"])) and latest<=result["finished"]
        with target.open("x",encoding="utf8") as f:
            json.dump(result,f,allow_nan=False)
    saved = json.loads(target.read_bytes())
    finished = saved["finished"]
    require(window(datetime.fromisoformat(finished)) and latest<=finished,"late evaluation")
    require(result["agreed"] and saved==dict(result,finished=finished,accepted=True),"conflict or changed result")
    print("accepted",finished,result["equal_prices"],result["state"]["mode"])


if __name__=="__main__":
    require(len(sys.argv)<=2,"one action")
    run(sys.argv[1] if len(sys.argv)==2 else "check")
