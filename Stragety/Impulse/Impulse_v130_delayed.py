# 离线分钟回放 python Stragety/Impulse/Impulse_v130_delayed.py。无交易接口，见 V130.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 前20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V128一手预留加2%，先卖后买各20分钟，模拟不同回报时间，存在未结委托则整批等待。
import pandas as pd
from breadth_core import market
from delayed_core import session,DELAYS,run
from main_data import ROOT
from validation_core import check_lock

OUT = ROOT/"v130"


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    results = []
    for label in "ABCDEF":
        data = market(label)
        assert data.days[0]>=pd.Timestamp("2020-01-01") and data.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",dtype=str,index_col=0,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(data.days[data.days.year>=2021])
        for stress in (True,False):
            for policy in DELAYS:
                results.append(run(data,stress,policy,plans,OUT))
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
