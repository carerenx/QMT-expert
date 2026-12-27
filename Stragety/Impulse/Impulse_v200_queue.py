# 离线观察 python Stragety/Impulse/Impulse_v200_queue.py。无参数，只读V116、V189，见V200.md，无实盘入口。
# 预排周前五日两榜各前十并集，每晚追加历史成交额上下界两榜前十。表外继续全池递补。
# 10点510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。20日成交额中位
# 至少1亿，价格大于3且低于90元、有量、涨跌绝对值低于9.3%。只显示核验顺序和已存观察。
from hashlib import sha256
import json
import subprocess
import sys
from order_guard import guard
from quotes94 import HERE,CODES
from snapshot115 import RAW
from watch_queue_core import initial,prepare_day,explain
from watch_review_core import sources

PLAN = "fb7f679cc33cdf5c7cc8874a6f76b173d9bc90ceb483edc89a0a484e0a096c84"
FOLDER = RAW.parents[1]/"v116"


def verified():
    result = subprocess.run([sys.executable,str(HERE/"Impulse_v189_watch.py")],capture_output=True,
                            timeout=210,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    guard(result.returncode==0,"V189 did not verify the current observation")
    status = json.loads(result.stdout)
    guard(status["read_only"] is True and status["status"] in ("waiting","not_captured","end_of_segment"),
          "not a verified observation")
    return status


def evidence(plan,checked):
    raw = (RAW.parent/"reconstruction.json").read_bytes()
    guard(sha256(raw).hexdigest()==plan["seed"],"wrong seed")
    seed = json.loads(raw)
    guard(seed["source"]=="retrospective" and seed["codes"]==CODES,"wrong seed universe")
    prior = seed["prior"]
    state = seed["state"]
    watch = initial(prior)
    parent = PLAN
    steps = [(day,stage) for day in plan["days"] for stage in ("morning","close")]
    stages = checked["stages"]
    guard(len(stages)<=len(steps),"extra stages")
    history = []
    report = dict(read_only=True,orders_allowed=False,status=checked["status"],seed=plan["seed"],
                  parent=checked["parent"],initial_week=watch,history=history)
    data = None
    for j,(day,stage) in enumerate(steps):
        if stage=="morning":
            data = dict(codes=CODES,prior=prior,state=state,sessions=prior["dates"]+[day])
            planned = prepare_day(data,watch)
            watch = planned["watch"]
        if j>=len(stages):
            guard(checked["next_day"]==day and checked["next_stage"]==stage and parent==checked["parent"],
                  "prefix mismatch")
            report.update(next_day=day,next_stage=stage)
            if stage=="morning":
                guard(planned["guide"]==checked["conditional"],"conditional levels changed")
                report["pending"] = planned
            return report
        item = stages[j]
        guard(item["day"]==day and item["stage"]==stage,"wrong stage order")
        folder = FOLDER/day/stage
        body = (folder/"record.json").read_bytes()
        record = json.loads(body)
        guard(record["parent"]==parent and record["plan"]==PLAN and record["day"]==day
              and record["kind"]==stage and record["finished"]==item["finished"],"record changed")
        parent = sha256(body).hexdigest()
        payload = record["payload"]
        if stage=="morning":
            observed = explain(data,planned,*sources(folder,day,CODES))
            state = payload["state"]
            guard(payload["agreed"] and not item["review"] and item["assessment"]=="consistent_observation",
                  "morning unverified")
            guard(all(observed[k]==state[k] for k in ("mode","targets","remaining"))
                  and observed["targets"]==item["targets"] and observed["mode"]==item["mode"],
                  "morning result changed")
            history.append(dict(day=day,prepared=planned,observed=observed))
        else:
            guard(payload["state"]==state and payload["prior"]["dates"]==data["sessions"][1:],"wrong close")
            prior = payload["prior"]
            history[-1]["close"] = item
    guard(parent==checked["parent"] and checked["status"]=="end_of_segment","missing end")
    report["unfinished_dip"] = checked["unfinished_dip"]
    return report


def run():
    guard(len(sys.argv)==1,"this check has no arguments")
    plan = json.loads((HERE/"forward116.json").read_bytes())
    token = json.dumps(plan,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    guard(sha256(token).hexdigest()==PLAN,"not the frozen plan")
    first = verified()
    report = evidence(plan,first)
    guard(verified()==first,"observation changed during review")
    return report


if __name__=="__main__":
    print(json.dumps(run(),ensure_ascii=False,indent=2,allow_nan=False))
