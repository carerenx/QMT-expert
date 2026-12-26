# 离线分钟复核 python Stragety/Impulse/Impulse_v160_paths.py。无实盘入口，见 V160.md。
# V81十日跌超4%优先取高波动五股12日，三日涨超2.5%取滞后动量五股3日，到期重评。
# 10点有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。先卖后买，纯退出最长60分钟。
# 急跌前三日半预算，三日反弹时第4日按等权差额加仓。枚举每年同次数的加仓时间，仅用于归因。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from main_data import ROOT
from branch_core import Branches
from recovery_core import budgets
from fixed_pool_core import decisions
from selection_core import market_cache,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v160"
BASE = ROOT/"v157"


def pool_run(label):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    codes = pd.read_csv(BASE/"members.csv",dtype=str)[label].dropna().tolist()
    folder = OUT/label
    folder.mkdir(parents=True,exist_ok=True)
    marks = {}
    cache,days = market_cache(set(codes),folder,marks=marks)
    assert len(cache)==len(codes)+1 and len(days)==1437
    m = assemble_pool(label,codes,cache,days)
    plans,signals = decisions(m)
    arms,events = budgets(m,plans,signals)
    old_events = pd.read_csv(BASE/(label+"_decisions.csv"),parse_dates=["asof","refill","end"])
    pd.testing.assert_frame_equal(events,old_events,rtol=0,atol=1e-12)
    assert len(events)==23 and events.confirmed.sum()==11 and events.complete.sum()==22
    prior = pd.read_csv(BASE/"results.csv").set_index(["pool","key"])
    name = label+"_confirmed"
    old = pd.read_csv(BASE/(name+"_targets.csv"),index_col=0,parse_dates=True,dtype=str)
    assert old.index.equals(plans.index) and old.values.tolist()==plans.values.tolist()
    for stress in (True,False):
        key = str(int(stress))+"_long"
        daily = pd.read_csv(BASE/"strict/10"/name/key/"daily.csv",index_col="day",parse_dates=True)
        tree = Branches(m,plans,events,marks,stress,daily)
        assert len(tree.labels)==1080 and len(arms["confirmed"][1])==11
        print(label,key,"audited",len(cache),"paths",len(tree.labels),flush=True)
        df = pd.DataFrame(tree.run())
        assert df.additions.eq(11).all() and df.actual.sum()==1 and df.pattern.is_unique
        assert (df.depth>=df.close_depth-1e-10).all()
        control = df[df.actual].iloc[0]
        earlier = prior.loc[(name,key)]
        assert abs(control.nav-earlier.final)<1e-5 and abs(control.depth-earlier.minute_dd)<1e-9
        assert abs(control.early-earlier.until_2025)<1e-5 and abs(control.early_depth-earlier.dd_2025)<1e-9
        assert control.orders==earlier.attempts and control.fills==earlier.executions
        assert abs(control.fees-earlier.fees)<1e-5 and control.stranded==earlier.stranded
        df.to_csv(folder/(key+".csv"),index=False)
        print(label,key,"done",tree.steps,control.nav,control.depth,flush=True)
    return label


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    keys = ["original","combined","turn7","E","F"]
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=len(keys)) as workers:
        assert list(workers.map(pool_run,keys))==keys
    rows = pd.concat([pd.read_csv(OUT/k/(key+".csv")) for k in keys for key in ("1_long","0_long")],
                     ignore_index=True)
    assert len(rows)==10800 and rows.actual.sum()==10
    rows.to_csv(OUT/"paths.csv",index=False)
