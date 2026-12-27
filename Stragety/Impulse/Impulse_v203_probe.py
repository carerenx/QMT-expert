# 离线检查 python Stragety/Impulse/Impulse_v203_probe.py。窗口内显式追加 capture 单次采集，见V203.md。
# 只读V116早盘与V200核查结果。触发或持有取五目标，否则仅用两方向四口径一致的条件前五。
# 10:08及10:09各采一次腾讯公开分时，比较t−2、t−3报价与收盘定稿。无交易、回填、自动调度。
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import subprocess
import sys
import urllib.request

from order_guard import guard
from pretrade_quote_core import (DAYS,STEPS,PLAN,ZONE,bind,check_clock,differences,digest,encode,
                                 evaluate,universe,window)
from quotes94 import HERE,CODES,sources
from snapshot115 import RAW
from watch_review_core import sources as morning_sources

CHAIN = RAW.parents[1]/"v116"
OUT = RAW.parents[1]/"v203"
FILES = ("Impulse_v203_probe.py","pretrade_quote_core.py","counter_quote_core.py","Impulse_v200_queue.py",
         "Impulse_v189_watch.py","watch_review_core.py","watch_queue_core.py","window_volume_core.py",
         "weekly_order_core.py","priority_core.py","dual_anchor_core.py","order_guard.py")


def now():
    return datetime.now(ZONE)


def pin():
    plan = dict(days=DAYS,steps=STEPS,parent=PLAN,
                files={f:digest((HERE/f).read_bytes().replace(b"\r\n",b"\n")) for f in FILES})
    guard(encode(json.loads((HERE/"forward203.json").read_bytes()))==encode(plan),"changed probe plan")
    return digest(encode(plan))


def verified():
    proc = subprocess.run([sys.executable,str(HERE/"Impulse_v200_queue.py")],capture_output=True,timeout=210,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),check=True)
    status = json.loads(proc.stdout)
    guard(status["orders_allowed"] is False and status["read_only"] is True,"observer required")
    return status


def prepare(status,day,t,token,live):
    guard(day in DAYS and t in STEPS,"unknown step")
    morning = CHAIN/day/"morning"
    body = (morning/"record.json").read_bytes()
    item = bind(status,day,body,live=live)
    scope = universe(item,*morning_sources(morning,day,CODES))
    return dict(day=day,index=t,parent=digest(body),plan=token,scope=scope)


def fetch(folder,day,t,c):
    url = sources(c)["minute"]
    start = now()
    guard(window(day,t,start),"request out of window")
    with urllib.request.urlopen(url,timeout=6) as response:
        body = response.read()
    end = now()
    with (folder/(c+"_minute.json")).open("xb") as f:
        f.write(body)
    return dict(code=c,url=url,start=start.isoformat(),end=end.isoformat(),sha256=digest(body))


def collect(context):
    day = context["day"]
    t = context["index"]
    folder = OUT/day/str(t)
    guard(window(day,t,now()),"outside capture window")
    folder.mkdir(parents=True,exist_ok=False)
    with (folder/"plan.json").open("xb") as f:
        f.write(encode(context))
    with ThreadPoolExecutor(3) as pool:
        jobs = {c:pool.submit(fetch,folder,day,t,c) for c in context["scope"]["codes"]}
        with (folder/"requests.jsonl").open("xb") as f:
            for code,job in jobs.items():
                try:
                    entry = job.result()
                except Exception as exc:
                    entry = dict(code=code,error=type(exc).__name__)
                f.write(encode(entry)+b"\n")
                f.flush()
    record = evaluate(folder,CHAIN/day/"morning",context)
    guard(pin()==context["plan"] and digest((CHAIN/day/"morning/record.json").read_bytes())==context["parent"],
          "plan changed during collection")
    record["finished"] = now().isoformat()
    check_clock(record)
    with (folder/"record.json").open("xb") as f:
        f.write(encode(record))
    return record


def review(status,token):
    items = []
    allowed = {OUT/day/str(t) for day in DAYS for t in STEPS}
    if OUT.exists():
        guard(set(OUT.glob("*/*"))<=allowed,"unknown observation")
    for day in DAYS:
        for t in STEPS:
            folder = OUT/day/str(t)
            if not folder.exists():
                continue
            context = prepare(status,day,t,token,False)
            guard((folder/"plan.json").read_bytes()==encode(context),"changed binding")
            record = evaluate(folder,CHAIN/day/"morning",context)
            saved = (folder/"record.json").read_bytes()
            record["finished"] = json.loads(saved)["finished"]
            check_clock(record)
            guard(encode(record)==saved and datetime.fromisoformat(record["finished"])<=now(),"changed record")
            entry = dict(day=day,index=t,sha256=digest(saved),record=record)
            if any(x["day"]==day and "close" in x for x in status["history"]):
                entry["differences"] = differences(record,CHAIN/day/"close")
            items.append(entry)
    return items


def current(stamp):
    day = stamp.date().isoformat()
    return next(((day,t) for t in STEPS if window(day,t,stamp)),None)


def run(capture):
    token = pin()
    step = current(now())
    if capture:
        guard(step is not None,"outside capture windows")
        day,t = step
        guard(not (OUT/day/str(t)).exists(),"already attempted")
        context = prepare(verified(),day,t,token,True)
        return dict(orders_allowed=False,captured=collect(context))
    status = verified()
    items = review(status,token)
    guard(pin()==token,"probe changed")
    return dict(orders_allowed=False,read_only=True,plan=token,current=current(now()),
                next_day=status.get("next_day"),next_stage=status.get("next_stage"),items=items)


if __name__=="__main__":
    guard(sys.argv[1:] in ([],["capture"]),"unknown argument")
    print(json.dumps(run(len(sys.argv)==2),ensure_ascii=False,allow_nan=False,indent=2))
