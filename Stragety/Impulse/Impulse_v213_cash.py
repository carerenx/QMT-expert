# 离线分钟复算 python Stragety/Impulse/Impulse_v213_cash.py。无交易接口，见V213.md。
# 比较原105与补七。十点510300十日跌超4%先取高波动五股12天，三日涨超2.5%取滞后动量五股3天。
# 量正、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。急跌半预算，三日确认后追加。
# 新买上限25%，纯退出最多60分钟。按实际上市日核验，比较3万、5万、10万连续及各年首个新信号。
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import pandas as pd
from capital_window_core import CAPITALS,POOLS,RULES,compare,replay,windows
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v213"


def run(args):
    pool,cash = args
    inputs = load(pool,OUT/str(cash))
    rows = []
    for period,first,end in windows(inputs.market.days,inputs.ranking):
        for rule in RULES:
            batch = replay(inputs,OUT,rule,cash,period,first,end)
            rows.extend(batch)
            print(pool,cash,period,rule,batch[-1]["gain"],batch[-1]["minute_dd"],flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=6) as workers:
        table = pd.DataFrame([r for batch in workers.map(run,product(POOLS,CAPITALS)) for r in batch])
    assert len(table)==96 and not table.duplicated(["pool","capital","period","rule"]).any()
    pairs = compare(table)
    table.to_csv(OUT/"summary.csv",index=False)
    pairs.to_csv(OUT/"pairs.csv",index=False)
    annual = pairs[pairs.period.isin([str(y) for y in range(2021,2026)])].copy()
    assert len(annual)==30
    annual["lower"] = annual.change_minute_dd<0
    annual["higher"] = annual.change_gain>0
    print(annual.groupby(["capital","rule"])[["lower","higher","both_improve"]].sum())
