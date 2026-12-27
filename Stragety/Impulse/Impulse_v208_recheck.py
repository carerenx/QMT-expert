# 离线复核 python Stragety/Impulse/Impulse_v208_recheck.py。仅检查已有连续快照，见V208.md。
# 510300十点十日跌超4%优先高波动五股，三日涨超2.5%滞后动量五股。3至90元、有量、
# 绝对涨跌低于9.3%、20日成交额中位至少1亿元。仅模拟空仓新入场，急跌半预算，单股上限25%。
# 用t−2、t−3分别复算。无信号的ETF条件场景单列。无联网、成交或交易接口。
from copy import deepcopy
from decimal import Decimal
import json
import subprocess
import sys

from first_batch_core import first_batch
from order_guard import guard
from paired_journal_core import COLUMNS
from pretrade_quote_core import DAYS,STEPS,digest,encode
from quotes94 import CODES,HERE
from snapshot115 import RAW
from watch_review_core import sources,exact

PROBE = "1b6b55fa78d75f1ba302a6b5d583e4546ec2dc54f792314f06d0d045d68dabfb"
CHAIN = RAW.parents[1]/"v116"


def verified():
    guard(digest(encode(json.loads((HERE/"forward203.json").read_bytes())))==PROBE,"probe plan changed")
    proc = subprocess.run([sys.executable,str(HERE/"Impulse_v203_probe.py")],capture_output=True,
                          timeout=240,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),check=True)
    data = json.loads(proc.stdout)
    guard(data["orders_allowed"] is False and data["read_only"] is True and data["plan"]==PROBE,
          "unverified probe")
    return data


def history(day,context):
    i = DAYS.index(day)
    body = (CHAIN/day/"morning/record.json").read_bytes()
    guard(digest(body)==context["parent"],"morning changed")
    row = json.loads(body)
    if i==0:
        raw = (RAW.parent/"reconstruction.json").read_bytes()
        prior = json.loads(raw)
        guard(digest(raw)==json.loads((HERE/"forward116.json").read_bytes())["seed"],"wrong seed")
    else:
        raw = (CHAIN/DAYS[i-1]/"close/record.json").read_bytes()
        guard(digest(raw)==row["parent"],"changed prior")
        prior = json.loads(raw)["payload"]
    data = prior["prior"]
    guard(data["codes"]==CODES and data["dates"][-1]==prior["state"]["date"]<day,"bad prior")
    bars = [dict(day=d,minute=240,codes=CODES,**{k:data[k][j] for k in COLUMNS})
            for j,d in enumerate(data["dates"])]
    return prior["state"],bars,sources(CHAIN/day/"morning",day,CODES)[0]


def stages(items):
    groups = {}
    for entry in items:
        d = entry["day"]
        j = entry["index"]
        guard(d in DAYS and j in STEPS and j not in groups.setdefault(d,{}),"wrong stage")
        record = entry["record"]
        ctx = record["context"]
        guard(digest(encode(record))==entry["sha256"] and ctx["day"]==d and ctx["index"]==j
              and ctx["plan"]==PROBE,"bad stage")
        groups[d][j] = entry
    return groups


def pick(entries,age,names,final):
    selected = {}
    for j in STEPS:
        entry = entries[j]
        records = entry["record"]["quotes"]
        window = {}
        for c in names:
            q = records[c]["samples"][3-age]
            if final:
                choices = [v for v in entry["differences"] if v["age"]==age and v["code"]==c]
                guard(len(choices)==1 and choices[0]["early"]==q,"closing pair changed")
                q = choices[0]["final"]
            window[c] = q
        selected[j+2] = window
    return selected


def check(day,entries):
    result = dict(day=day,available=sorted(entries))
    if set(entries)!=set(STEPS):
        return dict(result,status="incomplete")
    a,b = [entries[j]["record"] for j in STEPS]
    guard(dict(a["context"],index=39)==b["context"],"unrelated samples")
    closed = ["differences" in entries[j] for j in STEPS]
    guard(closed[0]==closed[1],"missing close")
    scope = a["context"]["scope"]
    names = scope["codes"]
    before = pick(entries,2,names,False)[40]
    later = pick(entries,3,names,False)[41]
    moved = []
    for c in names:
        guard(before[c]["label"]==later[c]["label"]=="1008","missing overlap")
        fields = [k for k in ("close","volume","turnover") if exact(before[c][k])!=exact(later[c][k])]
        if fields:
            moved.append(dict(code=c,changed=fields))
    result.update(mode=scope["mode"],changed_1008=moved,closed=closed[0])
    previous,bars,q = history(day,a["context"])
    if previous["targets"] or previous["remaining"] or previous["mode"]!="cash" or scope["carried"]:
        return dict(result,status="not_fresh_cash")
    if scope["diagnostic"]:
        guard(scope["mode"]=="cash" and not scope["targets"],"unexpected diagnostic")
        for age in (2,3):
            guard(not first_batch(bars,day,q,age,scope,{}),"nonempty control")
        result["observed_submissions"] = 0
    else:
        guard(scope["groups"]=={scope["mode"]:scope["targets"]},"inconsistent real selection")
    tests = []
    for mode,targets in scope["groups"].items():
        quotes = deepcopy(q)
        if scope["diagnostic"]:
            ratio = Decimal(".94" if mode=="dip" else "1.06")
            for item in quotes.values():
                item["close"][0] = float(Decimal(str(item["reference"][0]))*ratio)
        for age in (2,3):
            expected = dict(mode=mode,targets=targets)
            early = first_batch(bars,day,quotes,age,expected,pick(entries,age,targets,False))
            stats = dict(mode=mode,conditional=scope["diagnostic"],age=age,count=sum(r["submitted"] for r in early))
            if closed[0]:
                end = first_batch(bars,day,quotes,age,expected,pick(entries,age,targets,True))
                guard([v["code"] for v in early]==[v["code"] for v in end],"changed targets")
                stats["final_count"] = sum(r["submitted"] for r in end)
                for key in ("limit","qty","capacity","affordable","submitted"):
                    stats["changed_"+key] = [r["code"] for r,s in zip(early,end,strict=True) if r[key]!=s[key]]
            tests.append(stats)
    return dict(result,status="reconciled" if closed[0] else "await_close",checks=tests)


def run():
    guard(len(sys.argv)==1,"offline only")
    state = verified()
    days = stages(state["items"])
    rows = [check(d,days[d]) for d in DAYS if d in days]
    guard(not rows or state==verified(),"observation changed")
    return dict(read_only=True,orders_allowed=False,next_day=state.get("next_day"),next_stage=state.get("next_stage"),
                absent=[day for day in DAYS if day not in days],observations=rows)


if __name__=="__main__":
    print(json.dumps(run(),indent=2,allow_nan=False))
