# 离线演练 python Stragety/Impulse/Impulse_v207_cancel.py。无交易入口，见V207.md。
# 十点510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。20日成交额中位
# 至少1亿，价格3至90元、有量、绝对涨跌低于9.3%。急跌先半预算，三日确认后第四日追加。
# 新买限25%，纯退出最多60分钟，按上市日约束卖出。仅申报当根撮合，未足额终态仍在t+11。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from age_risk_core import measure
from capital_core import POOLS
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v207"


def run(pool):
    inputs = load(pool,OUT)
    return [r for rule in ("strict","sell") for age in (2,3) for r in measure(inputs,rule,age,OUT,rest_minutes=0)]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.DataFrame([r for batch in workers.map(run,POOLS) for r in batch])
    assert len(table)==180 and not table.duplicated(["pool","rule","age","period"]).any()
    table.to_csv(OUT/"risk.csv",index=False)
