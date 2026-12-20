# 离线检查 python Stragety/Impulse/Impulse_v98_forward.py，盘中只读采样追加 capture，见 V98.md。无交易入口。
# 12月21日10点观察510300，十日跌超4%优先选高波动五股12日，三日涨超2.5%选滞后动量五股3日。
# 20日成交额中位下界至少1亿、价3至90元、涨跌绝对值低于9.3%、有量。两源目标不一致则暂停。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
import urllib.request

import numpy as np
from check94 import bound
from observation_core import VERSION, observe, require
from quotes94 import HERE, RAW, CODES, load, sources, validate_snapshot, assess_etf

DAY = "2026-12-21"
OUT = HERE.parents[1]/"output/impulse/v98"
PLAN = HERE/"forward98.json"
ZONE = timezone(timedelta(hours=8))
KINDS = ("minute","five")


def now():
    return datetime.now(ZONE)


def in_window(t):
    return t.date().isoformat()==DAY and t.utcoffset()==timedelta(hours=8) and t.hour==10 and 1<=t.minute<5


def digest(data):
    return sha256(data).hexdigest()


def build(day):
    require(__debug__, "assertions required")
    validate_snapshot()
    require(assess_etf().forced_idle.iloc[-2:].all(), "idle seed")
    days = [x[0] for x in load("510300","daily") if x[0]<day][-21:]
    require(len(days)==21 and len(CODES)==106, "incomplete history")
    arrays = [bound(c,days) for c in CODES]
    prior = dict(codes=CODES,dates=days[1:])
    for i,k in enumerate(("reference","close","turnover")):
        prior[k] = np.asarray([a[i] for a in arrays]).T.tolist()
    require(np.min(np.median(prior["turnover"],axis=0)[1:])>=1e8,"turnover uncertain")
    state = dict(date=days[-1],codes=CODES,mode="cash",targets=[],remaining=0,version=VERSION)
    return dict(prior=prior,state=state,codes=CODES,sessions=days[1:]+[day])


def fingerprint(data):
    names = ["observation_core.py","original105.csv","check94.py","quotes94.py",Path(__file__).name]
    files = {n:digest((HERE/n).read_bytes().replace(b"\r\n",b"\n")) for n in names}
    return dict(day=DAY,version=VERSION,files=files,window="[10:01,10:05) UTC+08",inputs=digest(
        json.dumps(data,sort_keys=True,allow_nan=False).encode()))


def parse(code,day,minute,five):
    sym = ("sh" if code.startswith(("5","6")) else "sz")+code
    require(minute["code"]==0,"bad response")
    rows = [x for x in minute["data"][sym]["data"] if x["date"]==day.replace("-","")]
    require(len(rows)==1,"missing or duplicate day")
    row = rows[0]
    ticks = [r.split() for r in row["data"]]
    expected = [f"{930+i:04}" for i in range(30)]+["1000","1001"]
    require([x[0] for x in ticks[:32]]==expected and sum(x[0]=="1000" for x in ticks)==1,"grid")
    require(all(int(a[2])<=int(b[2]) and float(a[3])<=float(b[3]) for a,b in zip(ticks[:30],ticks[1:31])),"cumulative")
    volume = (int(ticks[30][2])-int(ticks[29][2]))*100
    price = float(ticks[30][1])
    other = [x for x in five if x["day"]==day+" 10:00:00"]
    require(len(other)==1 and int(other[0]["volume"])>0,"five-minute bar")
    bar = other[0]
    second = float(bar["close"])
    require(all(0<float(bar["low"])<=p<=float(bar["high"]) for p in (price,second)),"range")
    return [float(row["prec"]),volume,price,second]


def evaluate(data,folder):
    day = data["sessions"][-1]
    values = []
    for c in CODES:
        raw = [json.loads((folder/f"{c}_{k}.json").read_bytes()) for k in KINDS]
        values.append(parse(c,day,*raw))
    matrix = np.asarray(values).T
    expected = data["prior"]["close"][-1]
    if day in ("2026-12-17","2026-12-18"):
        expected = [bound(c,data["sessions"][-2:])[0][0] for c in CODES]
    require(np.array_equal(matrix[0],expected),"reference changed, check corporate actions")
    stamp = day+"T10:00:00+08:00"
    result = {}
    for i,k in enumerate(KINDS,2):
        quote = dict(time=stamp,bar_times=[stamp]*106,codes=CODES,complete=True,
                     reference=matrix[0],volume=matrix[1],close=matrix[i])
        result[k] = observe(**data,quote=quote)
    result["agreed"] = result["minute"]["state"]==result["five"]["state"]
    result["equal_prices"] = int((matrix[2]==matrix[3]).sum())
    return result


def fetch(job):
    code,kind = job
    url = sources(code)[kind]
    start = now()
    require(in_window(start),"outside window")
    with urllib.request.urlopen(url,timeout=9) as response:
        body = response.read()
    end = now()
    name = f"{code}_{kind}.json"
    (OUT/DAY/name).write_bytes(body)
    return dict(name=name,start=start.isoformat(),end=end.isoformat(),url=url,sha256=digest(body))


def capture(data):
    require(in_window(now()),"outside window")
    folder = OUT/DAY
    folder.mkdir(parents=True,exist_ok=False)
    plan = fingerprint(data)
    require(plan==json.loads(PLAN.read_bytes()),"freeze mismatch")
    (folder/"plan.json").write_bytes(PLAN.read_bytes())
    jobs = [(c,k) for c in CODES for k in KINDS]
    with ThreadPoolExecutor(3) as pool:
        futures = [pool.submit(fetch,j) for j in jobs]
        with (folder/"requests.jsonl").open("x",encoding="utf8") as f:
            for job,future in zip(jobs,futures):
                try:
                    record = future.result()
                except Exception as exc:
                    record = dict(job=job,error=str(exc))
                print(json.dumps(record),file=f,flush=True)
    records = [json.loads(r) for r in (folder/"requests.jsonl").read_bytes().splitlines()]
    require(len(records)==212 and all("error" not in r and in_window(datetime.fromisoformat(r["end"]))
            and digest((folder/r["name"]).read_bytes())==r["sha256"] for r in records),"incomplete or late")
    result = evaluate(data,folder)
    result["finished"] = now().isoformat()
    require(in_window(datetime.fromisoformat(result["finished"])),"late decision")
    (folder/"result.json").write_text(json.dumps(result,allow_nan=False),encoding="utf8")
    require(result["agreed"],"conflicting targets")
    print(result["minute"]["state"]["mode"])


if __name__=="__main__":
    data = build(DAY)
    require(fingerprint(data)==json.loads(PLAN.read_bytes()),"freeze mismatch")
    if sys.argv[1:]==["capture"]:
        capture(data)
    else:
        require(len(sys.argv)==1,"unexpected arguments")
        for d in ("2026-12-17","2026-12-18"):
            r = evaluate(build(d),RAW)
            require(r["agreed"] and r["minute"]["state"]["mode"]=="cash","rehearsal")
            print("rehearsal",d,r["equal_prices"])
        print("frozen",DAY,"in window",in_window(now()))
