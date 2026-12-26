# 离线分钟风险检查 python Stragety/Impulse/Impulse_v153_intraday.py。无实盘入口，见 V153.md。
# V147严格压力成交，完整、急跌半预算及整手优先。按实际模拟分笔、股息和241个分钟收盘计算回撤。
# 10点十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日，到期再评估。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。旧仓先卖、买入限整手、纯退出最长60分钟。
import numpy as np
import pandas as pd
from intraday_risk_core import account,measure
from main_data import ROOT,times
from selection_core import market_cache,calendar
from validation_core import check_lock

OUT = ROOT/"v153"
BASE = ROOT/"v147"


def run():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = pd.read_csv(BASE/"members.csv",dtype=str)
    keys = ("original","combined","turn7")
    members = set().union(*(set(pools[k]) for k in keys))
    marks = {}
    cache,days = market_cache(members,OUT,marks=marks)
    assert set(cache)==set(marks)==members|{"510300"}
    for c,item in marks.items():
        assert item["price"].shape==item["traded"].shape==(1437,241)
        assert np.array_equal(item["price"][:,-1],cache[c]["close"])
        assert np.array_equal(item["price"][:,:115],cache[c]["bars"][:,:,3])
    print("coverage",len(cache),days[0],days[-1],flush=True)
    full = calendar()
    index = times(full)
    grid = index[index.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    benchmark = pd.read_csv(BASE/"results.csv")
    benchmark = benchmark[(benchmark.key=="1_long")&(benchmark.window==10)&
                          (benchmark.flat_rule=="strict")].set_index("pool")
    rows = []
    ledgers = []
    for k in keys:
        for suffix in ("","_half","_lots"):
            name = k+suffix
            arrays,df = account(name,cache,marks,days,grid,BASE,'1_long')
            stats = measure(name,arrays,df,grid)
            old = benchmark.loc[name]
            assert abs(stats["close_dd"]+old.dd)<1e-9 and abs(stats["final"]-old.final)<1e-5
            rows.append(stats)
            ledgers.append(df)
            print(name,stats["minute_dd"],stats["extra"],stats["hidden"],flush=True)
    pd.DataFrame(rows).to_csv(OUT/"risk.csv",index=False)
    pd.concat(ledgers,ignore_index=True).to_csv(OUT/"days.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    run()
