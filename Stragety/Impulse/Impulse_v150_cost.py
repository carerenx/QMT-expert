# 离线分钟回放 python Stragety/Impulse/Impulse_v150_cost.py。无实盘入口，见 V150.md。
# 十日跌超4%高波动五股12日优先，三日涨超2.5%滞后动量五股3日，到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。V137压力strict余单10分钟。
# 急跌半预算不足一手时优先低成本、同价按信号顺序。19个季度起点与末年，分别持有12个月账户。
import pandas as pd
from main_data import ROOT
from fixed_pool_core import decisions
from selection_core import market_cache,assemble_pool
from validation_core import check_lock
from restart_core import window,case
from cost_order_core import ByCost

OUT = ROOT/"v150"


def replay():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    members = pd.read_csv(ROOT/"v148/members.csv",dtype=str)
    assert members.equals(pd.read_csv(ROOT/"v149/members.csv",dtype=str))
    members.to_csv(OUT/"members.csv",index=False)
    cache,days = market_cache(set(members.values.flatten()),OUT)
    assert len(cache)==148
    print("coverage",len(cache),days[0],days[-1],flush=True)
    rows = []
    quarters = list(pd.date_range("2021-01-01","2025-07-01",freq="QS"))
    last = pd.Timestamp("2025-08-07")
    for k in members:
        m = assemble_pool(k,members[k].tolist(),cache,days)
        plans,signals = decisions(m)
        assert signals.equals(pd.read_csv(ROOT/"v147"/(k+"_signals.csv")))
        for begin in quarters+[last]:
            experiment = window(plans,signals,begin,begin+pd.DateOffset(years=1))
            stamp = begin.strftime("%Y%m%d" if begin==last else "%Y%m")
            for capital in (29700,30000,30300,10000,50000,100000):
                row = case(m,experiment,OUT,stamp,capital,"lots",allocate=ByCost)
                row.update(method="cost",supplement=begin==last)
                rows.append(row)
            pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        del m


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    replay()
