# 只读离线检查 python Stragety/Impulse/Impulse_v238_partial.py。仅12月28日收盘漏采后，见V238.md。
# 复核原空仓观察和10:08、10:09分时。仅以V237的ETF上下6%假设检验量价变化，禁止补录、推进或交易。
import json
import subprocess
import sys
import pandas as pd
from main_data import ROOT
from order_guard import guard
from overlap_check_core import compare,FIELDS
from paired_journal_core import COLUMNS
from pretrade_quote_core import digest,encode,evaluate,check_clock,universe
from quotes94 import CODES,HERE
from single_sheet_core import DAY,load
from watch_review_core import sources

PARENT = "42dde0d5f5f114b264bfa43b2e79620dfc3aa86db1c452f2ddd6392abd79c99e"
PROBE = "1b6b55fa78d75f1ba302a6b5d583e4546ec2dc54f792314f06d0d045d68dabfb"
STAMPS = {38:"9ae823241c8f2a39d3c65ab43cded0b97cd353a4c1939ba901397226aa45525e",
          39:"e0948256d01294edcba5f1095835d1c43b57a8222a0fd2f9edec7692a9f3f13e"}


def verify_status(code,status):
    guard(code==2 and status["status"]=="missed" and status["read_only"] is True,"requires a verified miss")
    guard(status["next_day"]==DAY and status["next_stage"]=="close" and status["parent"]==PARENT,
          "unexpected chain")
    guard(len(status["stages"])==1,"unexpected history")
    obs = status["stages"][0]
    guard(obs["assessment"]=="consistent_observation" and obs["day"]==DAY and obs["stage"]=="morning"
          and not obs["review"] and obs["mode"]=="cash" and obs["targets"]==[],"unverified morning")
    return obs


def status_now():
    proc = subprocess.run([sys.executable,str(HERE/"Impulse_v189_watch.py")],capture_output=True,
                          timeout=210,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    result = verify_status(proc.returncode,json.loads(proc.stdout))
    guard(all(not (ROOT/k/DAY/"close").exists() for k in ("v116","v125")),"unexpected closing material")
    return result


def evidence(scope):
    plan = json.loads((HERE/"forward203.json").read_bytes())
    guard(digest(encode(plan))==PROBE,"wrong snapshot plan")
    for name,sha in plan["files"].items():
        guard(digest((HERE/name).read_bytes().replace(b"\r\n",b"\n"))==sha,"changed frozen source")
    entries = {}
    folder = ROOT/"v116"/DAY/"morning"
    guard(digest((folder/"record.json").read_bytes())==PARENT,"morning mismatch")
    for t,stamp in STAMPS.items():
        path = ROOT/"v203"/DAY/str(t)
        saved = (path/"record.json").read_bytes()
        guard(digest(saved)==stamp,"changed probe record")
        context = dict(day=DAY,index=t,parent=PARENT,plan=PROBE,scope=scope)
        guard(encode(context)==(path/"plan.json").read_bytes(),"changed binding")
        record = evaluate(path,folder,context)
        record["finished"] = json.loads(saved)["finished"]
        check_clock(record)
        guard(encode(record)==saved,"inconsistent snapshots")
        entries[t] = dict(record=record)
    return entries


def run():
    guard(__debug__ and len(sys.argv)==1,"requires assertions and no arguments")
    obs = status_now()
    prior,_,prepared = load()
    pair,counters = sources(ROOT/"v116"/DAY/"morning",DAY,CODES)
    data = dict(prepared=prepared,observed=dict(obs,carried=False))
    scope = universe(data,pair,counters)
    entries = evidence(scope)
    bars = [dict(day=d,minute=240,codes=CODES,**{k:prior[k][i] for k in COLUMNS})
            for i,d in enumerate(prior["dates"])]
    test = pd.DataFrame(compare(DAY,bars,pair,scope,entries,False))
    guard(len(test)==40 and not test.duplicated(["mode","age","code","version"]).any(),"missing comparisons")
    rows = []
    for (mode,age),part in test.groupby(["mode","age"]):
        early = part[part.version=="t08"].set_index("code")
        later = part[part.version=="t09"].set_index("code")
        guard(early.index.equals(later.index) and len(early)==5,"missing stock")
        rows.append(dict(mode=mode,age=age,first="t08",last="t09",
                         **{k:int(early[k].ne(later[k]).sum()) for k in FIELDS}))
    pd.testing.assert_frame_equal(pd.DataFrame(rows),pd.read_csv(HERE/"V237_morning.csv"),check_exact=True)
    guard(status_now()==obs and evidence(scope)==entries,"changed during audit")
    return dict(read_only=True,orders_allowed=False,day=DAY,close="missed",mode=obs["mode"],
                triggers=0,probe_records=len(entries),matched_scenarios=len(test),
                close_verified=False,advance_allowed=False)


if __name__=="__main__":
    print(json.dumps(run()))
