# 离线预算检查 python Stragety/Impulse/Impulse_v215_review.py。仅复核V116、V200和V203，见V215.md。
# 仅假设五万元空仓。十点510300十日跌超4%取高波动五股，三日涨超2.5%取滞后动量五股。
# 急跌半预算，单只新买不超25%，按参考价1.095估算一手费用及2%预留。无联网、采样、实盘或下单入口。
import json
import subprocess
import sys
from budget_observation_core import CASH,morning,night
from order_guard import guard
from pretrade_quote_core import DAYS,PLAN,STEPS,digest,encode
from quotes94 import CODES,HERE
from snapshot115 import RAW
from watch_review_core import sources

CHAIN = RAW.parents[1]/"v116"
PROBE = "1b6b55fa78d75f1ba302a6b5d583e4546ec2dc54f792314f06d0d045d68dabfb"


def inspect_program(name):
    proc = subprocess.run([sys.executable,str(HERE/name)],capture_output=True,timeout=300,
                          check=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    data = json.loads(proc.stdout)
    guard(data["read_only"] is True and data["orders_allowed"] is False,"not a read-only check")
    return data


def observation():
    queue = inspect_program("Impulse_v200_queue.py")
    guard(queue["status"] in ("waiting","not_captured","end_of_segment"),"unverified observation")
    probes = {}
    if queue["history"]:
        archive = inspect_program("Impulse_v203_probe.py")
        guard(archive["plan"]==PROBE and all(archive.get(k)==queue.get(k) for k in ("next_day","next_stage")),
              "inconsistent archive")
        for item in archive["items"]:
            day = item["day"]
            t = item["index"]
            record = item["record"]
            guard(t in STEPS and day in DAYS and t not in probes.setdefault(day,{}) and
                  digest(encode(record))==item["sha256"] and record["context"]["plan"]==PROBE,"wrong record")
            probes[day][t] = record
    return queue,probes


def review(queue,probes):
    body = (RAW.parent/"reconstruction.json").read_bytes()
    guard(digest(body)==queue["seed"],"wrong starting history")
    previous = json.loads(body)
    parent = PLAN
    rows = []
    report = dict(read_only=True,orders_allowed=False,assumed_empty_cash=CASH,
                  observation=queue["status"],parent=queue["parent"],history=rows)
    guard(set(probes)<={item["day"] for item in queue["history"]},"probe without morning")
    for j,item in enumerate(queue["history"]):
        day = item["day"]
        guard(day==DAYS[j] and day==item["observed"]["day"],"calendar changed")
        folder = CHAIN/day/"morning"
        raw = (folder/"record.json").read_bytes()
        guard(json.loads(raw)["parent"]==parent,"wrong morning parent")
        parent = digest(raw)
        pair = sources(folder,day,CODES)[0]
        rows.append(morning(previous["state"],item["observed"],parent,pair,probes.get(day,{})))
        if "close" in item:
            raw = (CHAIN/day/"close/record.json").read_bytes()
            record = json.loads(raw)
            guard(record["parent"]==parent,"wrong close parent")
            previous = record["payload"]
            parent = digest(raw)
    guard(parent==queue["parent"],"changed observation")
    if "pending" in queue:
        guard(queue["next_stage"]=="morning" and queue["next_day"]==queue["pending"]["day"],"wrong next day")
        report["pending"] = night(queue["pending"],previous["prior"],previous["state"])
    return report


def run():
    guard(len(sys.argv)==1,"offline check takes no arguments")
    status = observation()
    report = review(*status)
    guard(observation()==status,"observation changed while reading")
    return report


if __name__=="__main__":
    print(json.dumps(run(),indent=2,allow_nan=False))
