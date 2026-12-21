# 离线演练 python Stragety/Impulse/Impulse_v104_close.py。收盘只读采样追加 fetch，复核追加 verify。见 V104.md。
# 仅更新V81观察输入，无下单。核对前收、参考价、成交量与15点累计额，滚动20天，保留已核实的昨日状态。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import sys
import urllib.request
import numpy as np
from check94 import bound
from observation_core import require, VERSION
from quotes94 import HERE,RAW,CODES,load,validate_snapshot,sources
from rolling_core import advance

ROOT = HERE.parents[1]/"output/impulse"
DAY = "2026-12-21"
NEXT = "2026-12-22"
SNAP = ROOT/"v98"/DAY
OUT = ROOT/"v104"/DAY
ZONE = timezone(timedelta(hours=8))
KINDS = ("daily","cross","minute")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def window(t):
    return t.utcoffset()==timedelta(hours=8) and DAY+"T16:00"<=t.isoformat()[:16]<NEXT+"T09:15"


def read(folder,c,k):
    data = json.loads((folder/f"{c}_{k}.json").read_bytes())
    if k=="cross":
        return data
    symbol = ("sh" if c.startswith(("5","6")) else "sz")+c
    require(data["code"]==0,"source error")
    return data["data"][symbol]["day" if k=="daily" else "data"]


def only(items,key,value):
    matches = [x for x in items if x[key]==value]
    require(len(matches)==1,"missing or duplicate record")
    return matches[0]


def closed(folder,c,prev,day,morning):
    daily = read(folder,c,"daily")
    old = only(daily,0,prev)
    new = only(daily,0,day)
    require(daily.index(new)==daily.index(old)+1,"skipped daily")
    cross = only(read(folder,c,"cross"),"day",day)
    date = day.replace("-","")
    ticks = only(read(folder,c,"minute"),"date",date)
    seen = only(read(morning,c,"minute"),"date",date)
    require(ticks["data"][:31]==seen["data"][:31] and ticks["prec"]==seen["prec"],"morning revised")
    rows = [x.split() for x in ticks["data"]]
    last = only(rows,0,"1500")
    require(rows[30][0]=="1000" and int(last[2])>=int(rows[30][2]) and
            float(last[3])>=float(rows[30][3]),"partial day")
    ref = Decimal(old[2])
    if len(new)!=6:
        require(len(new)==7 and set(new[6])=={"nd","fh_sh","djr","cqr","FHcontent"} and
                new[6]["cqr"]==day and new[6]["djr"]==prev,"unknown corporate action")
        ref -= Decimal(new[6]["fh_sh"])/10
    require(Decimal(ticks["prec"])==ref,"reference mismatch")
    for i,k in enumerate(("open","close","high","low"),1):
        require(Decimal(new[i])==Decimal(cross[k]),"daily price mismatch")
    require(Decimal(new[2])==Decimal(last[1]),"close mismatch")
    volume = int(last[2])*100
    require(volume>0 and abs(volume-int(cross["volume"]))<=100 and
            abs(volume-float(new[5])*100)<=100,"volume mismatch")
    amount = float(last[3])
    require(0<float(new[4])<=amount/volume<=float(new[3]),"invalid daily amount")
    return float(old[2]),float(ref),float(new[2]),amount


def refresh(folder,day,morning):
    validate_snapshot()
    require(day in ("2026-12-18",DAY),"unsupported session")
    dates = [v[0] for v in load("510300","daily") if v[0]<day][-21:]
    require(len(dates)==21 and dates[-1]==("2026-12-17" if day!=DAY else "2026-12-18"),"calendar")
    prior = dict(codes=CODES,dates=dates[1:])
    arrays = [bound(c,dates) for c in CODES]
    for i,k in enumerate(("reference","close","turnover")):
        prior[k] = np.asarray([a[i] for a in arrays]).T
    limits = []
    for c in CODES:
        daily = load(c,"daily")
        cross = load(c,"cross")
        bounds = []
        for d in dates[1:]:
            row = only(daily,0,d)
            other = only(cross,"day",d)
            require(Decimal(row[3])==Decimal(other["high"]),"high mismatch")
            shares = int(other["volume"])
            bounds.append([(float(row[4])-.011)*max(0,shares-100),(float(row[3])+.011)*(shares+100)])
        limits.append(bounds)
    prior["turnover"] = np.asarray(limits)[:,:,0].T
    prior["upper"] = np.asarray(limits)[:,:,1].T
    fresh = np.asarray([closed(folder,c,dates[-1],day,morning) for c in CODES]).T
    require(np.array_equal(fresh[0],prior["close"][-1]),"previous close revised")
    bar = dict(day=day,codes=CODES,reference=fresh[1],close=fresh[2],turnover=fresh[3],upper=fresh[3])
    updated = advance(prior,day,dates[1:]+[day],bar)
    for k in ("reference","close","turnover","upper"):
        updated[k] = updated[k].tolist()
    require(np.min(np.median(updated["turnover"],axis=0)[1:])>=1e8,"review liquidity bounds")
    return updated


def seed():
    raw = (SNAP/"result.json").read_bytes()
    require(digest(raw)=="89a8fec1508f0982ca9168bef88893a1598ee6bbe8bcd186a8761170ff960639","result changed")
    ledger = (SNAP/"requests.jsonl").read_bytes()
    require(digest(ledger)=="4bed395b18125c14383a57c150f515a5fb439ff289629a2dd177d361db5761f7","manifest changed")
    for line in ledger.splitlines():
        record = json.loads(line)
        require(digest((SNAP/record["name"]).read_bytes())==record["sha256"],"snapshot changed")
    result = json.loads(raw)
    state = result["minute"]["state"]
    require(result["agreed"] and state==result["five"]["state"] and state["date"]==DAY and
            state["version"]==VERSION and state["codes"]==CODES,"state mismatch")
    return state


def fetch_one(job):
    c,k = job
    start = datetime.now(ZONE)
    require(window(start),"outside window")
    url = sources(c)[k]
    name = f"{c}_{k}.json"
    with urllib.request.urlopen(url,timeout=12) as f:
        body = f.read()
    end = datetime.now(ZONE)
    (OUT/name).write_bytes(body)
    return dict(url=url,name=name,start=start.isoformat(),end=end.isoformat(),sha256=digest(body))


def run(action):
    require(__debug__,"assertions required")
    state = seed()
    if action=="check":
        for c in CODES:
            for day in ("20261215","20261216","20261217","20261218"):
                require(only(read(SNAP,c,"minute"),"date",day)["data"]==
                        only(read(RAW,c,"minute"),"date",day)["data"],"history revised")
        updated = refresh(RAW,"2026-12-18",SNAP)
        require(updated["dates"][-1]=="2026-12-18","unexpected rehearsal")
        print("rehearsal",len(CODES),min(np.median(updated["turnover"],axis=0)[1:]),"seed",state["date"])
        return
    jobs = [(c,k) for c in CODES for k in KINDS]
    if action=="fetch":
        require(window(datetime.now(ZONE)),"outside window")
        OUT.mkdir(parents=True,exist_ok=False)
        with ThreadPoolExecutor(3) as pool:
            futures = [pool.submit(fetch_one,job) for job in jobs]
            with (OUT/"requests.jsonl").open("x",encoding="utf8") as f:
                for job,future in zip(jobs,futures):
                    try:
                        record = future.result()
                    except Exception as exc:
                        record = dict(job=job,error=str(exc))
                    print(json.dumps(record),file=f,flush=True)
    require(action in ("fetch","verify"),"unknown command")
    records = (OUT/"requests.jsonl").read_bytes().splitlines()
    require(len(records)==len(jobs),"incomplete")
    for job,line in zip(jobs,records):
        r = json.loads(line)
        c,k = job
        require(r["name"]==f"{c}_{k}.json" and r["url"]==sources(c)[k] and r["start"]<=r["end"] and
                all(window(datetime.fromisoformat(r[x])) for x in ("start","end")) and
                digest((OUT/r["name"]).read_bytes())==r["sha256"],"invalid acquisition")
    prior = refresh(OUT,DAY,SNAP)
    payload = dict(prior=prior,state=state,codes=CODES,sessions=prior["dates"]+[NEXT])
    body = json.dumps(payload,sort_keys=True,allow_nan=False).encode()
    path = OUT/"next.json"
    if action=="fetch":
        with path.open("xb") as f:
            f.write(body)
    require(path.read_bytes()==body,"input changed")
    print("next",NEXT,digest(body))


if __name__=="__main__":
    require(len(sys.argv)<=2,"one action")
    run(sys.argv[1] if len(sys.argv)==2 else "check")
