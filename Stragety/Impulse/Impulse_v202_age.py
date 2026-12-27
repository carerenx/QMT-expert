# 离线回放 python Stragety/Impulse/Impulse_v202_age.py。无实盘入口，见V202.md。
# 十点510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。价格3至90元、
# 有量、绝对涨跌低于9.3%、20日成交额中位至少1亿元。急跌先半预算，三日确认后第四日追加。
# 普通新买限25%，纯退出最多60分钟。保持V193撮合和上市日约束，比较t−2及t−3取价。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from age_risk_core import measure
from capital_core import POOLS
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v202"


def run(pool):
    inputs = load(pool,OUT)
    return [r for rule in ("strict","sell") for age in (2,3) for r in measure(inputs,rule,age,OUT,rest_minutes=10)]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.DataFrame([r for batch in workers.map(run,POOLS) for r in batch])
    assert len(table)==180 and not table.duplicated(["pool","rule","age","period"]).any()
    table.to_csv(OUT/"risk.csv",index=False)
