# 离线核验 python Stragety/Impulse/Impulse_v116_segment.py。当前时窗单次只读采样追加 capture，见 V116.md。
# 原105股10点价3至90元、涨跌绝对值低于9.3%、有量、20日成交额中位至少1亿。
# 510300十日跌超4%优先高波动五股12天，三日涨超2.5%滞后动量五股3天。四状态一致且收盘复核才跨日。无交易。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
import urllib.request
from close_chain import roll
from observation_core import require
from paired_core import decide
from quotes94 import HERE,CODES,sources
from snapshot115 import manifest as archive_manifest,RAW

DAYS = ["2026-12-"+str(d) for d in (28,29,30,31)]
OUT = RAW.parents[1]/"v116"
ZONE = timezone(timedelta(hours=8))
PLAN = HERE/"forward116.json"
SEED = "eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
ARCHIVE = "a35c55b3b57bf3545e70b2d132c1819c624264a8ecebc39a31bfcadab9d0273c"
STEPS = [(d,k) for d in DAYS for k in ("morning","close")]


def now():
    return datetime.now(ZONE)


def digest(data):
    return sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()


def plan():
    files = [Path(__file__).name,"close_chain.py","paired_core.py","rolling_core.py","observation_core.py",
             "quotes94.py","original105.csv","snapshot115.py","Impulse_v115_gap.py"]
    return dict(seed=SEED,archive=ARCHIVE,days=DAYS,morning="[10:02,10:05)",close="[16:00,23:00)",zone="+08:00",
                files={f:digest((HERE/f).read_bytes().replace(b"\r\n",b"\n")) for f in files})


def allowed(step,t):
    day,kind = step
    if t.date().isoformat()!=day or t.utcoffset()!=timedelta(hours=8):
        return False
    if kind=="morning":
        return t.hour==10 and 2<=t.minute<5
    return 16<=t.hour<23


def jobs(kind):
    keys = ("minute","five") if kind=="morning" else ("daily","cross","minute")
    return {f"{c}_{k}.json":sources(c)[k] for c in CODES for k in keys}


def fetch(step,folder,name,url):
    start = now()
    require(allowed(step,start),"outside window")
    with urllib.request.urlopen(url,timeout=10) as response:
        body = response.read()
    end = now()
    with (folder/name).open("xb") as f:
        f.write(body)
    return dict(name=name,url=url,start=start.isoformat(),end=end.isoformat(),sha256=digest(body))


def collect(step,folder,parent):
    require(allowed(step,now()),"not in scheduled session "+str(step))
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"parent.txt").write_bytes(parent.encode())
    with ThreadPoolExecutor(3) as pool:
        tasks = {n:pool.submit(fetch,step,folder,n,url) for n,url in jobs(step[1]).items()}
        with (folder/"requests.jsonl").open("x",encoding="utf8") as f:
            for name,task in tasks.items():
                try:
                    record = task.result()
                except Exception as exc:
                    record = dict(name=name,error=str(exc))
                print(json.dumps(record),file=f,flush=True)


def check(step,folder,parent):
    require((folder/"parent.txt").read_bytes()==parent.encode(),"previous stage changed")
    raw = (folder/"requests.jsonl").read_bytes()
    records = [json.loads(r) for r in raw.splitlines()]
    expected = jobs(step[1])
    require([r["name"] for r in records]==list(expected),"incomplete manifest")
    for r in records:
        name = r["name"]
        require("error" not in r and r["url"]==expected[name],"source failed "+name)
        require(r["start"]<=r["end"] and all(allowed(step,datetime.fromisoformat(r[k])) for k in ("start","end")),"late response")
        require(digest((folder/name).read_bytes())==r["sha256"],"response changed "+name)
    return digest(raw),max(r["end"] for r in records)


def run(capture=False):
    require(plan()==json.loads(PLAN.read_bytes()),"plan changed")
    require(digest(archive_manifest())==ARCHIVE,"archive changed")
    raw = (RAW.parent/"reconstruction.json").read_bytes()
    require(digest(raw)==SEED,"seed changed")
    seed = json.loads(raw)
    require(seed["source"]=="retrospective" and seed["state"]["date"]=="2026-12-25" and
            seed["state"]["mode"]=="cash" and seed["codes"]==CODES,"invalid seed")
    previous = RAW
    data = {k:seed[k] for k in ("prior","state","codes")}
    data["sessions"] = data["prior"]["dates"]+[DAYS[0]]
    parent = digest(encode(plan()))
    for step in STEPS:
        day,kind = step
        folder = OUT/day/kind
        fresh = not folder.exists()
        if fresh:
            require(not any((OUT/d/k).exists() for d,k in STEPS[STEPS.index(step)+1:]),"skipped stage")
            if not capture:
                print("next",day,kind,"parent",parent)
                return
            collect(step,folder,parent)
        manifest,latest = check(step,folder,parent)
        if kind=="morning":
            require(data["sessions"][-1]==day,"wrong input date")
            morning = folder
            result = decide(data,lambda c,k:json.loads((folder/f"{c}_{k}.json").read_bytes()))
            payload = result
        else:
            require(data["sessions"][-1]==day,"wrong closing date")
            payload = roll(data,result,previous,morning,folder)
            previous = folder
            data = {k:payload[k] for k in ("prior","state","codes")}
            if day!=DAYS[-1]:
                data["sessions"] = data["prior"]["dates"]+[DAYS[DAYS.index(day)+1]]
        saved = folder/"record.json"
        finished = now().isoformat() if fresh else json.loads(saved.read_bytes())["finished"]
        record = dict(day=day,kind=kind,parent=parent,manifest=manifest,finished=finished,payload=payload)
        record["plan"] = digest(encode(plan()))
        if fresh:
            require(allowed(step,datetime.fromisoformat(finished)) and latest<=finished,"outside evaluation window")
            with saved.open("xb") as f:
                f.write(encode(record))
        require(saved.read_bytes()==encode(record),"record changed")
        require(latest<=finished and allowed(step,datetime.fromisoformat(finished)),"late evaluation")
        require(result["agreed"],"conflicting states")
        parent = digest(encode(record))
        print(day,kind,finished,parent,payload.get("revisions",payload.get("equal_prices")),result["state"]["mode"])
        if fresh:
            return
    require(not capture,"plan finished")


if __name__=="__main__":
    require(sys.argv[1:] in ([],["capture"]),"bad command")
    run(sys.argv[1:]==["capture"])
