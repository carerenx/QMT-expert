# 离线逐分钟账本 python Stragety/Impulse/Impulse_v174_journal.py。无实盘入口，见V174.md。
# 宽基10点十日跌超4%优先取前20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。急跌先半预算，第3日收盘较首日10点转正，
# 第4日才按差额追加。普通新买限25%，纯退出最多60分钟。5万元两种卖出假设，重复回报不得重复申报。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import BASE,POOLS,folder,compare
from check_pool142 import labels
from fixed_pool_core import decisions
from main_data import ROOT
from paper_session_core import generate
from selection_core import market_cache,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v174"
REFERENCES = {"strict":ROOT/"v168","sell":ROOT/"v169"}


def verify(pool,table):
    reference = pd.read_csv(BASE/(pool+"_decisions.csv"))
    assert len(reference)==23 and len(table)==1355 and table.day.is_unique
    assert list(table.day[table.decide==1])==list(reference["asof"])
    assert list(table.day[table.positive==1])==list(reference.loc[reference.confirmed,"asof"])
    assert set(table.day[table.refill==1])==set(reference.loc[reference.confirmed,"refill"])
    assert table.close_repeat.sum()==69 and table.positive.sum()==11
    expected = pd.Series(1.,index=table.day)
    for event in reference.itertuples():
        expected.loc[event.day:event.end] = .5
        if event.confirmed:
            expected.loc[event.refill:event.end] = 1.
    assert table.exposure.tolist()==expected.tolist()


def run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    dest = OUT/pool
    dest.mkdir(parents=True,exist_ok=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    cache,days = market_cache(set(members),dest)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}
    m = assemble_pool(pool,members,cache,days)
    plans,signals = decisions(m)
    plans.index = plans.index.strftime("%Y-%m-%d")
    schedule = labels(plans,signals)
    rules = list(REFERENCES)
    if pool=="original":
        rules.append("default")
    for key in rules:
        path = dest/key
        path.mkdir(exist_ok=True)
        options = {} if key=="default" else dict(capital=50000,flat_rule=key)
        with TemporaryDirectory(dir=path) as temp:
            tables,rows = generate(Path(temp)/"simulation.db",m,schedule,"limited",**options)
        for filename,table in tables.items():
            table.to_csv(path/(filename+".csv"),index=False)
        rows.to_csv(path/"minutes.csv",index=False)
        verify(pool,rows)
        source = ROOT/"v164"/pool/"limited" if key=="default" else folder(REFERENCES[key],"original",50000,pool,"1_long")
        compare(path,source)
        if key=="default":
            pd.testing.assert_frame_equal(pd.read_csv(path/"minutes.csv"),pd.read_csv(source/"minutes.csv"))
        assert rows.orders.sum()==len(tables["orders"]) and rows.fills.sum()==len(tables["fills"])
        print("verified",pool,key,rows.orders.sum(),rows.fills.sum(),rows.repeats.sum(),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    frames = []
    for pool in POOLS:
        for rule in REFERENCES:
            frame = pd.read_csv(OUT/pool/rule/"minutes.csv")
            frame["flat_rule"] = rule
            frames.append(frame)
    days = pd.concat(frames,ignore_index=True)
    assert len(days)==13550 and not days.duplicated(["pool","day","flat_rule"]).any()
    days.to_csv(OUT/"days.csv",index=False)
    days.groupby(["pool","flat_rule"]).sum(numeric_only=True).to_csv(OUT/"totals.csv")
