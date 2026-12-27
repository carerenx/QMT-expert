# 离线检查 python Stragety/Impulse/Impulse_v189_watch.py。只读已保存的V116，无采集、实盘入口，见V189.md、V190.md。
# 十点宽基十日跌超4%优先20日高波动五股持12日，三日涨超2.5%取滞后动量五股3日。成交额中位1亿、
# 3至90元、有量、绝对涨跌低于9.3%。关键量额待核、两路目标或急跌第三日确认分歧均停止。
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
import subprocess
import sys

from dual_anchor_core import check_pair
from order_guard import guard
from quotes94 import HERE,CODES
from snapshot115 import RAW
from watch_review_core import preview,review,sources

PIN = "fb7f679cc33cdf5c7cc8874a6f76b173d9bc90ceb483edc89a0a484e0a096c84"
FOLDER = RAW.parents[1]/"v116"
ZONE = timezone(timedelta(hours=8))


def locked_plan():
    plan = json.loads((HERE/"forward116.json").read_bytes())
    raw = json.dumps(plan,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    guard(sha256(raw).hexdigest()==PIN,"plan changed")
    for name,expected in plan["files"].items():
        guard(sha256((HERE/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==expected,"pinned file changed")
    return plan


def validated():
    verified = subprocess.run([sys.executable,str(HERE/"Impulse_v116_segment.py")],capture_output=True,
                              timeout=90,check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    return verified.stdout.decode("utf8").strip().splitlines()


def clock_status(day,kind,now):
    guard(now.utcoffset()==timedelta(hours=8) and kind in ("morning","close"),"invalid local clock")
    hours = ("10:02","10:05") if kind=="morning" else ("16:00","23:00")
    start,end = [datetime.fromisoformat(day+"T"+value+":00+08:00") for value in hours]
    return "waiting" if now<start else "not_captured" if now<end else "missed"


def segment(plan,lines,now):
    raw = (RAW.parent/"reconstruction.json").read_bytes()
    guard(sha256(raw).hexdigest()==plan["seed"],"wrong seed")
    seed = json.loads(raw)
    guard(seed["source"]=="retrospective" and seed["codes"]==CODES,"wrong seed type")
    calendar = seed["prior"]["dates"]+plan["days"]
    data = {k:seed[k] for k in ("prior","state","codes")}
    records = []
    anchors = None
    parent = PIN
    for day in plan["days"]:
        data["sessions"] = data["prior"]["dates"]+[day]
        for kind in ("morning","close"):
            current = FOLDER/day/kind
            if not current.exists():
                guard(lines[len(records):]==[f"next {day} {kind} parent {parent}"],"unverified prefix")
                status = clock_status(day,kind,now)
                result = dict(stages=records,status=status,next_day=day,next_stage=kind,parent=parent)
                if status!="missed" and kind=="morning":
                    result["conditional"] = preview(data)
                return result
            entry = (current/"record.json").read_bytes()
            row = json.loads(entry)
            guard(row["parent"]==parent and row["day"]==day and row["kind"]==kind and row["plan"]==PIN,
                  "wrong stage")
            guard(datetime.fromisoformat(row["finished"])<=now,"future stage")
            parent = sha256(entry).hexdigest()
            guard(lines[len(records)].split()[:4]==[day,kind,row["finished"],parent],"wrong verification")
            payload = row["payload"]
            detail = dict(day=day,stage=kind,finished=row["finished"])
            if kind=="morning":
                quotes,counters = sources(current,day,CODES)
                info = review(data,quotes,counters)
                state = info["state"]
                guard(state==payload["state"] and payload["agreed"],"official state disagreement")
                detail.update(mode=state["mode"],targets=state["targets"],assessment=info["assessment"],
                              review=info["review"],minute=info["minute"],five=info["five"],eligible=info["eligible"])
                if info["review"]:
                    return dict(stages=records+[detail],status="needs_review",parent=parent)
                if state["mode"]=="dip" and state["remaining"]==11:
                    anchors = dict(data=data,quotes=quotes,closes=[])
            else:
                guard(state==payload["state"] and payload["prior"]["dates"]==data["sessions"][1:],"wrong close")
                if anchors is not None:
                    p = payload["prior"]
                    anchors["closes"].append(dict(code="510300",day=day,minute=240,
                                                  reference=p["reference"][-1][0],close=p["close"][-1][0]))
                    if len(anchors["closes"])==3:
                        closes = {k:anchors["closes"] for k in ("minute","five")}
                        confirmed = check_pair(anchors["data"],anchors["quotes"],closes,calendar,day)
                        detail["confirmation"] = confirmed["confirmed"]
                        anchors = None
                    else:
                        detail["confirmation"] = "incomplete"
                data = {k:payload[k] for k in ("prior","state","codes")}
            records.append(detail)
    guard(len(records)==len(lines),"unrecognized stage")
    return dict(stages=records,status="end_of_segment",parent=parent,unfinished_dip=anchors is not None)


def main():
    guard(len(sys.argv)==1,"read-only check takes no arguments")
    plan = locked_plan()
    lines = validated()
    result = segment(plan,lines,datetime.now(ZONE))
    guard(locked_plan()==plan and validated()==lines,"observation changed during review")
    print(json.dumps(dict(result,read_only=True),sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False))
    if result["status"] in ("needs_review","missed"):
        raise SystemExit(2)


if __name__=="__main__":
    main()
