# 只读检查 python Stragety/Impulse/Impulse_v237_overlap.py。仅V236已留存的12月28日无信号案例，见V237.md。
# 原ETF两路均空仓；下调及上调参考价6%作条件检验。5万元，急跌半预算，急涨全预算，普通新买25%上限。
# 固定其余输入，替换同一10:08分时的两份返回值，核对首批限价和股数。无新采样、交易或实盘入口。
import json
import subprocess
import sys
import pandas as pd
from main_data import ROOT
from order_guard import guard
from overlap_check_core import compare,FIELDS
from paired_journal_core import COLUMNS
from pretrade_quote_core import digest,encode
from quotes94 import CODES,HERE
from single_sheet_core import DAY,SEED
from watch_review_core import sources

MORNING = "42dde0d5f5f114b264bfa43b2e79620dfc3aa86db1c452f2ddd6392abd79c99e"
RECORDS = {38:"9ae823241c8f2a39d3c65ab43cded0b97cd353a4c1939ba901397226aa45525e",
           39:"e0948256d01294edcba5f1095835d1c43b57a8222a0fd2f9edec7692a9f3f13e"}


def verify():
    proc = subprocess.run([sys.executable,str(HERE/"Impulse_v203_probe.py")],capture_output=True,timeout=300,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),check=True)
    proof = json.loads(proc.stdout)
    guard(proof["read_only"] is True and proof["orders_allowed"] is False,"invalid observer")
    entries = [r for r in proof["items"] if r["day"]==DAY]
    records = {r["index"]:r for r in entries}
    guard(len(entries)==2 and set(records)==set(RECORDS),"incomplete evidence")
    for t,r in records.items():
        guard(digest(encode(r["record"]))==r["sha256"]==RECORDS[t],"changed receipt")
        context = r["record"]["context"]
        guard(context["day"]==DAY and context["index"]==t and context["parent"]==MORNING,"wrong binding")
    return records


def run():
    guard(len(sys.argv)==1 and __debug__,"requires assertions and no arguments")
    records = verify()
    closed = "differences" in records[38]
    guard(("differences" in records[39])==closed,"inconsistent close")
    folder = ROOT/"v116"/DAY/"morning"
    guard(digest((folder/"record.json").read_bytes())==MORNING,"morning changed")
    raw = (ROOT/"v115/reconstruction.json").read_bytes()
    guard(digest(raw)==SEED,"seed changed")
    prior = json.loads(raw)["prior"]
    guard(prior["codes"]==CODES and prior["dates"][-1]=="2026-12-25","wrong history")
    bars = [dict(day=d,minute=240,codes=CODES,**{k:prior[k][j] for k in COLUMNS})
            for j,d in enumerate(prior["dates"])]
    scope = records[38]["record"]["context"]["scope"]
    guard(scope==records[39]["record"]["context"]["scope"],"inconsistent scope")
    quotes = sources(folder,DAY,CODES)[0]
    rows = compare(DAY,bars,quotes,scope,records,closed)
    data = pd.DataFrame(rows).set_index(["mode","age","code","version"]).sort_index()
    guard(data.index.is_unique and len(data)==(60 if closed else 40) and verify()==records,"changed inputs")
    both = []
    for (mode,age),part in data.groupby(level=["mode","age"]):
        for first,last in [("t08","t09")]+([("t08" if age==2 else "t09","close")] if closed else []):
            a = part.xs(first,level="version")
            b = part.xs(last,level="version")
            guard(a.index.equals(b.index) and len(a)==5,"different stocks")
            both.append(dict(mode=mode,age=age,first=first,last=last,**{k:int(a[k].ne(b[k]).sum()) for k in FIELDS}))
    out = ROOT/"v237"/("close" if closed else "morning")
    out.mkdir(exist_ok=True,parents=True)
    data.to_csv(out/"scenarios.csv")
    summary = pd.DataFrame(both)
    summary.to_csv(out/"summary.csv",index=False)
    print(summary.to_string(index=False))


if __name__=="__main__":
    run()
