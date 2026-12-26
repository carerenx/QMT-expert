# 离线检查 python Stragety/Impulse/Impulse_v164_checkpoint.py。无实盘入口，见 V164.md。
# 10点十日跌超4%优先取20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期再选。
# 有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。先卖后买，纯退出最长60分钟。
# 急跌先半预算，第3日宽基收盘较第1日10点转正则第4日按差额追加，对照普通新买限25%。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from check_pool142 import labels
from fixed_pool_core import decisions
from main_data import ROOT
from paper_session_core import generate
from selection_core import market_cache,assemble_pool
from validation_core import check_lock

BASE = ROOT/"v157"
OUT = ROOT/"v164"
POOLS = ["original","combined","turn7","E","F"]


def compare(tables,records,pool,policy):
    directory = OUT/pool/policy
    directory.mkdir(exist_ok=True)
    source = BASE/"strict/10"/(pool+"_confirmed")/"1_long"
    if policy=="limited":
        source = ROOT/"v163/all/20210104/30000/confirmed"/pool/"1_long"
    for key,frame in tables.items():
        if "date" in frame:
            frame["date"] = frame.date.dt.strftime("%Y-%m-%d")
        old = pd.read_csv(source/(key+".csv"),dtype={"code":str})
        pd.testing.assert_frame_equal(frame,old,check_dtype=False,rtol=0,atol=1e-7,obj=pool+"/"+key)
        frame.to_csv(directory/(key+".csv"),index=False)
    reference = pd.read_csv(BASE/(pool+"_decisions.csv"))
    assert len(reference)==23 and len(records)==1355
    assert list(records.day[records.decide==1])==list(reference["asof"])
    assert list(records.day[records.positive==1])==list(reference.loc[reference.confirmed,"asof"])
    allowed = set(reference.loc[reference.confirmed,"refill"])
    assert set(records.day[records.refill==1])<=allowed
    assert records.close_repeat.sum()==69 and records.positive.sum()==11
    expected = pd.Series(1.,index=records.day)
    for event in reference.itertuples():
        expected.loc[event.day:event.end] = .5
        if event.confirmed:
            expected.loc[event.refill:event.end] = 1.
    assert records.exposure.tolist()==expected.tolist()
    records.to_csv(directory/"minutes.csv",index=False)


def run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    folder = OUT/pool
    folder.mkdir(parents=True,exist_ok=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    cache,days = market_cache(set(members),folder)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}
    m = assemble_pool(pool,members,cache,days)
    plans,signals = decisions(m)
    plans.index = plans.index.strftime("%Y-%m-%d")
    schedule = labels(plans,signals)
    for policy in ("confirmed","limited"):
        with TemporaryDirectory(dir=folder) as temp:
            tables,records = generate(Path(temp)/"simulation.db",m,schedule,policy)
            compare(tables,records,pool,policy)
        print(pool,policy,records.orders.sum(),records.fills.sum(),records.extra_names.sum(),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    output = pd.concat([pd.read_csv(OUT/p/k/"minutes.csv") for p in POOLS for k in ("confirmed","limited")],
                       ignore_index=True)
    assert len(output)==13550 and not output.duplicated(["day","pool","policy"]).any()
    output.to_csv(OUT/"days.csv",index=False)
    output.groupby(["pool","policy"]).sum(numeric_only=True).to_csv(OUT/"totals.csv")
