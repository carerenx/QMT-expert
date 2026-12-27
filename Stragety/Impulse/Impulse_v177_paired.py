# 离线检查 python Stragety/Impulse/Impulse_v177_paired.py。无实盘入口，见V177.md。
# 仅复现原历史对照，旧账本未限制新增股份上市日期。修正路径见V193.md。
# 10点510300十日跌超4%优先取20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。两路及成交额上下界四套状态需一致。
# 急跌先半预算，两起点至第三日收盘均转正才在第四日差额追加，普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import BASE,POOLS
from fixed_pool_core import decisions
from main_data import ROOT
from paired_replay_core import simulate
from selection_core import market_cache,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v177"
RULES = ("strict","sell")


def compare(dest,pool,rule,m):
    ref = ROOT/"v174"/pool/rule
    for key in ("orders","fills","daily","minutes"):
        f = key+".csv"
        actual = pd.read_csv(dest/f,dtype={"code":str})
        old = pd.read_csv(ref/f,dtype={"code":str})
        if key in ("daily","minutes"):
            assert list(old.day[:2])==["2021-01-04","2021-01-05"]
            if key=="daily":
                assert old.nav.iloc[:2].eq(50000).all() and old.targets.iloc[:2].eq(0).all()
            else:
                assert old.orders.iloc[:2].eq(0).all() and old.fills.iloc[:2].eq(0).all()
                columns = ["day","pool","orders","fills","fees","minutes","batches","repeats","callbacks",
                           "pinned","extended","refill","decide","positive","close_repeat","exposure"]
                old = old[columns]
                actual = actual[columns]
            old = old.iloc[2:].reset_index(drop=True)
        pd.testing.assert_frame_equal(actual,old,check_dtype=False,rtol=0,atol=1e-7,obj=pool+"/"+rule+"/"+key)
    plans,signals = decisions(m)
    rows = pd.read_csv(dest/"minutes.csv",keep_default_na=False)
    assert len(rows)==1353 and rows.day.tolist()==plans.index[2:].strftime("%Y-%m-%d").tolist()
    assert rows.picks.tolist()==[" ".join(c for c in group if c!="cash") for group in plans.iloc[2:].values]
    fires = rows[((rows["mode"]=="dip")&(rows.left==11))|((rows["mode"]=="jump")&(rows.left==2))]
    assert list(fires.day)==list(signals.day)
    assert rows.positive.sum()==rows.refill.sum()==11 and rows.close_repeat.sum()==69


def run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    folder = OUT/pool
    folder.mkdir(exist_ok=True,parents=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    cache,days = market_cache(set(members),folder)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}
    m = assemble_pool(pool,members,cache,days)
    for rule in RULES:
        dest = folder/rule
        dest.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=dest) as tmp:
            result = simulate(Path(tmp)/"account.db",m,rule,"2021-01-06",listing_policy="legacy")
        for name,frame in result.items():
            frame.to_csv(dest/(name+".csv"),index=False)
        compare(dest,pool,rule,m)
        print("verified",pool,rule,len(result["orders"]),len(result["fills"]),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    frames = [pd.read_csv(OUT/p/r/"minutes.csv") for p in POOLS for r in RULES]
    table = pd.concat(frames,ignore_index=True)
    assert len(table)==13530 and not table.duplicated(["pool","flat_rule","day"]).any()
    table.to_csv(OUT/"days.csv",index=False)
    table.groupby(["pool","flat_rule"]).sum(numeric_only=True).to_csv(OUT/"totals.csv")
