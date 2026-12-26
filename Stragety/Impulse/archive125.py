# 离线检查 python Stragety/Impulse/archive125.py。限窗口单次采样 python Stragety/Impulse/archive125.py capture
# V116正常时交给冻结程序。历史链中断后只保存当前窗口双源原始响应，无选股、交易或补录。见 V125.md。
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
import subprocess
import sys
import urllib.request
from observation_core import require
from paired_core import parse_pair
from quotes94 import CODES,HERE,OUT as SAMPLE,sources

ROOT = SAMPLE.parent
OUT = ROOT/"v125"
CHAIN = ROOT/"v116"
PROGRAM = HERE/"Impulse_v116_segment.py"
ZONE = timezone(timedelta(hours=8))
DAYS = ["2026-12-"+str(d) for d in range(28,32)]
STEPS = [(day,k) for day in DAYS for k in ("morning","close")]


def now():
    return datetime.now(ZONE)


def current(t):
    require(t.utcoffset()==timedelta(hours=8),"wrong zone")
    day = t.date().isoformat()
    if day in DAYS:
        if t.hour==10 and 2<=t.minute<5:
            return day,"morning"
        if 16<=t.hour<23:
            return day,"close"
    return None


def jobs(kind):
    require(kind in ("morning","close"),"unknown stage")
    keys = ("minute","five") if kind=="morning" else ("minute","five","daily","cross")
    return {f"{c}_{k}.json":sources(c)[k] for c in CODES for k in keys}


def write(path,body):
    with path.open("xb") as f:
        f.write(body)


def encode(value):
    return json.dumps(value,sort_keys=True,allow_nan=False).encode()


def fetch(step,path,name,url):
    start = now()
    require(current(start)==step,"late start")
    with urllib.request.urlopen(url,timeout=10) as response:
        body = response.read()
    finish = now()
    write(path/name,body)
    return dict(name=name,url=url,start=start.isoformat(),end=finish.isoformat(),sha256=sha256(body).hexdigest())


def classify(step,returncode,output):
    day,kind = step
    if (CHAIN/day/kind).exists() or (OUT/day/kind).exists():
        return "already_started"
    if returncode:
        return "chain_error" if step!=STEPS[0] else "stop"
    fields = output.strip().splitlines()[-1].split() if output.strip() else []
    if len(fields)!=5 or fields[0]!="next" or fields[3]!="parent" or tuple(fields[1:3]) not in STEPS:
        return "stop"
    due = STEPS.index(tuple(fields[1:3]))
    index = STEPS.index(step)
    if due==index:
        return "normal"
    return "missed" if due<index else "stop"


def collect(step,reason):
    require(reason in ("missed","chain_error") and current(now())==step,"not a fallback window")
    day,kind = step
    require(not (CHAIN/day/kind).exists(),"normal stage already started")
    path = OUT/day/kind
    path.mkdir(parents=True,exist_ok=False)
    meta = dict(day=day,kind=kind,reason=reason,usage="archive_only",started=now().isoformat())
    write(path/"archive.json",encode(meta))
    with (path/"requests.jsonl").open("xb") as log,ThreadPoolExecutor(3) as pool:
        tasks = {pool.submit(fetch,step,path,n,u):n for n,u in jobs(kind).items()}
        for task in as_completed(tasks):
            try:
                row = task.result()
            except Exception as error:
                row = dict(name=tasks[task],error=type(error).__name__)
            log.write(encode(row)+b"\n")
            log.flush()
    raw = (path/"requests.jsonl").read_bytes()
    write(path/"seal.txt",sha256(encode(meta)+raw).hexdigest().encode())
    return check(step)


def check(step):
    day,kind = step
    path = OUT/day/kind
    require(not (path/"record.json").exists(),"unexpected decision")
    header = (path/"archive.json").read_bytes()
    meta = json.loads(header)
    require((meta["day"],meta["kind"])==step and meta["usage"]=="archive_only" and
            meta["reason"] in ("missed","chain_error"),"wrong archive")
    started = datetime.fromisoformat(meta["started"])
    require(current(started)==step,"bad start")
    raw = (path/"requests.jsonl").read_bytes()
    require((path/"seal.txt").read_text()==sha256(header+raw).hexdigest(),"manifest changed")
    expected = jobs(kind)
    values = {}
    for line in raw.splitlines():
        row = json.loads(line)
        name = row["name"]
        require(name in expected and name not in values and row.get("url")==expected[name],"failed request "+name)
        a = datetime.fromisoformat(row["start"])
        b = datetime.fromisoformat(row["end"])
        require(started<=a<=b and current(a)==current(b)==step,"late response")
        body = (path/name).read_bytes()
        require(sha256(body).hexdigest()==row["sha256"],"body changed")
        values[name] = json.loads(body)
    require(values.keys()==expected.keys(),"incomplete archive")
    for c in CODES:
        parse_pair(c,day,values[c+"_minute.json"],values[c+"_five.json"])
        if kind=="close":
            sym = ("sh" if c[0] in "56" else "sz")+c
            daily = values[c+"_daily.json"]
            require(daily["code"]==0,"daily source failure")
            rows = [r for r in daily["data"][sym]["day"] if r[0]==day]
            other = [r for r in values[c+"_cross.json"] if r["day"]==day]
            require(len(rows)==len(other)==1 and all(0<float(rows[0][i])==float(other[0][k])<float("inf")
                    for i,k in enumerate(("open","close","high","low"),1)),"daily mismatch "+c)
    return len(values)


def run(capture=False):
    if not capture:
        failures = []
        for step in STEPS:
            if (OUT/step[0]/step[1]).exists():
                try:
                    print("archive_only",step,check(step))
                except (ValueError,OSError,KeyError,TypeError,IndexError) as exc:
                    failures.append((step,str(exc)))
        require(not failures,"unverified archives "+str(failures))
        print("current",current(now()))
        return
    step = current(now())
    require(step is not None,"outside window")
    plan = json.loads((HERE/"forward116.json").read_bytes())
    require(plan["days"]==DAYS,"calendar changed")
    for name in ("quotes94.py","original105.csv","Impulse_v116_segment.py"):
        digest = sha256((HERE/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        require(digest==plan["files"][name],"collection inputs changed")
    cmd = [sys.executable,str(PROGRAM)]
    status = subprocess.run(cmd,capture_output=True,check=False)
    route = classify(step,status.returncode,status.stdout.decode("utf8",errors="replace"))
    require(current(now())==step,"window ended")
    if route=="normal":
        subprocess.run(cmd+["capture"],check=True)
    elif route in ("missed","chain_error"):
        print("archive_only",step,route,collect(step,route))
    else:
        raise ValueError(route)


if __name__=="__main__":
    require(__debug__ and sys.argv[1:] in ([],["capture"]),"invalid command")
    run(bool(sys.argv[1:]))
