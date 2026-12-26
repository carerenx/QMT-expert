# 离线恢复核验 python Stragety/Impulse/Impulse_v124_recover.py。仅历史缓存，无交易，见 V124.md。
# 10点510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点有量、3至90元、涨跌绝对值低于9.3%。核对跨日恢复和剩余期限。
from datetime import datetime,timedelta
from hashlib import sha256
import json
import numpy as np
import pandas as pd
from archive_core import ROOT,LOCKS,first,timings
from close_chain import roll,read as historical
from observation_core import require
from paired_core import decide,parse_pair
from quotes94 import CODES,RAW as OLD,validate_snapshot
from rolling_core import bounded
from snapshot115 import RAW,manifest
from verify106 import MORNING,CLOSE,read
from verify110 import FOLDER

OUT = ROOT/"v124"
SECOND_CLOSE = ROOT/"v111/2026-12-22/close"
DAYS = ["2026-12-21","2026-12-22","2026-12-23"]


def window(day,next_day,close_end,received):
    require((day,next_day) in list(zip(DAYS,DAYS[1:])),"unverified calendar")
    for stamp in (close_end,received):
        require(stamp.utcoffset()==timedelta(hours=8),"wrong time zone")
    require(close_end.date().isoformat()==day and 16<=close_end.hour<23,"wrong close")
    return received.date().isoformat()==next_day and received.hour==10 and 2<=received.minute<5 and received>close_end


def extract(day,c,minute,five):
    sym = ("sh" if c[0] in "56" else "sz")+c
    require(minute["code"]==0,"source error")
    match = [r for r in minute["data"][sym]["data"] if r["date"]==day.replace("-","")]
    require(len(match)==1,"wrong historical day")
    record = match[0]
    rows = record["data"]
    require(len(rows)>=33,"incomplete historical grid")
    short = rows[:31]+[r.split()[0] for r in rows[31:33]]
    tick = dict(date=record["date"],prec=record["prec"],data=short)
    bar = [b for b in five if b["day"]==day+" 10:00:00"]
    item = dict(code=0,data={sym:dict(data=[tick])})
    parse_pair(c,day,item,bar)
    return item,bar


def snapshot(folder,day):
    return {c:extract(day,c,read(folder/f"{c}_minute.json"),read(folder/f"{c}_five.json")) for c in CODES}


def reconcile(pairs,retained):
    require(set(pairs)==set(CODES),"partial recovery")
    for (c,k),value in retained.items():
        require(c in pairs and k in ("minute","five"),"unexpected evidence")
        require(pairs[c][0 if k=="minute" else 1]==value,"historical conflict")


def reader(pairs):
    return lambda c,k:pairs[c][0 if k=="minute" else 1]


def evaluate(data,pairs):
    result = decide(data,reader(pairs))
    require(result["agreed"],"disagreement")
    values = np.array([parse_pair(c,data["sessions"][-1],*pairs[c]) for c in CODES]).T
    stamp = data["sessions"][-1]+"T10:00:00+08:00"
    scenarios = {"actual":result["state"]}
    for mode,factor in (("dip",.94),("jump",1.06)):
        states = []
        for i in (2,3):
            px = values[i].copy()
            px[0] = round(values[0,0]*factor,3)
            quote = dict(codes=CODES,complete=True,time=stamp,bar_times=[stamp]*len(CODES),
                         reference=values[0],volume=values[1],close=px)
            states.extend(x["state"] for x in bounded(**data,quote=quote))
        require(all(s==states[0] and s["mode"]==mode for s in states),"synthetic disagreement")
        scenarios[mode] = states[0]
    return result,scenarios


def end(folder):
    return max(datetime.fromisoformat(json.loads(x)["end"]) for x in (folder/"requests.jsonl").read_bytes().splitlines())


def rebase(prior,close):
    # V104 re-estimated the old nineteen bounds from its daily snapshot.
    low = np.asarray(prior["turnover"]).copy()
    high = np.asarray(prior["upper"]).copy()
    for j,c in enumerate(CODES):
        daily = historical(close,c,"daily")[-20:]
        cross = historical(close,c,"cross")[-20:]
        for i,day in enumerate(prior["dates"][:-1]):
            require(day==daily[i][0]==cross[i]["day"],"misaligned bounds")
            volume = int(cross[i]["volume"])
            low[i,j] = (float(daily[i][4])-.011)*max(0,volume-100)
            high[i,j] = (float(daily[i][3])+.011)*(volume+100)
    require(np.all(low<=np.asarray(prior["turnover"])) and
            np.all(high>=np.asarray(prior["upper"])),"old value outside bounds")
    return dict(prior,turnover=low.tolist(),upper=high.tolist())


def experiment(data,previous,close,source,next_day):
    day = data["sessions"][-1]
    received = end(source) if source==FOLDER else None
    timely = received is not None and window(day,next_day,end(close),received)
    pairs = snapshot(source,day)
    reconcile(pairs,{})
    result,states = evaluate(data,pairs)
    recovered = roll(data,result,previous,source,close)
    next_input = {k:recovered[k] for k in ("prior","state","codes")}
    if day==DAYS[0]:
        next_input["prior"] = rebase(next_input["prior"],close)
    next_input["sessions"] = next_input["prior"]["dates"]+[next_day]
    following = snapshot(source,next_day) if timely else None
    rows = []
    for case,state in states.items():
        remaining = None
        if following is not None:
            after = decide(dict(next_input,state=state),reader(following))
            require(after["agreed"],"next-day conflict")
            remaining = after["state"]["remaining"]
            if case!="actual":
                require(after["state"]["targets"]==state["targets"] and remaining==state["remaining"]-1,
                        "holding clock reset")
        rows.append(dict(day=day,source=str(source.relative_to(ROOT)),case=case,received=received,
                         timely_inputs=timely,targets=" ".join(state["targets"]),remaining=state["remaining"],
                         next_remaining=remaining))
    return next_input,pairs,result,states,rows


def main():
    validate_snapshot()
    for folder in LOCKS:
        timings(folder)
    assert sha256((CLOSE/"next.json").read_bytes()).hexdigest()=="0c537170199e9b317d1f71731dcfd5a7e3a51103576c1878a785c7d1cf265f0e"
    assert sha256(manifest()).hexdigest()=="a35c55b3b57bf3545e70b2d132c1819c624264a8ecebc39a31bfcadab9d0273c"
    late = json.loads(manifest())
    assert all(r["start"].startswith("2026-12-26") for r in late)
    data = first()
    results = []
    for i,previous,close,source,original in [(0,OLD,CLOSE,FOLDER,MORNING),(1,CLOSE,SECOND_CLOSE,RAW,FOLDER)]:
        day = DAYS[i]
        assert data["sessions"][-1]==day
        next_input,pairs,result,states,rows = experiment(data,previous,close,source,DAYS[i+1])
        # Original morning is opened for comparison only after reconstruction.
        truth = snapshot(original,day)
        reconcile(pairs,{(c,k):reader(truth)(c,k) for c in CODES for k in ("minute","five")})
        saved = read(original/"result.json")
        assert pairs==truth and (result,states)==evaluate(data,truth)
        assert result["state"]["mode"]=="cash"
        assert result["state"]==(saved["minute"]["state"] if i==0 else saved["state"])
        if i==0:
            assert snapshot(RAW,day)==truth
            second = read(CLOSE/"next.json")
            assert next_input["prior"]==second["prior"]
            assert next_input["state"]==second["state"]
        else:
            assert evaluate(second,truth)==(result,states)
        results.extend(rows)
        data = next_input
    table = pd.DataFrame(results)
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT/"recovery.csv",index=False)
    print(table.to_string(index=False))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
