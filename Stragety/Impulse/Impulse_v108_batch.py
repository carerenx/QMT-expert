# 离线检查 python Stragety/Impulse/Impulse_v108_batch.py。无实盘入口，见 V108.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日，沿用V101延后5分钟。
# 先卖后买各20分钟，整批预留，每股余单等待5根。构造完成后才读取对应模拟回报。
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from batch_check import replay_batches

OUT = ROOT/"v108"


def run(m,stress):
    folder = ROOT/"v101"/m.pool/f"{int(stress)}_5"
    return replay_batches(m,stress,folder,1)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    rows = []
    for label in "ABCDEF":
        m = market(label)
        for stress in (False,True):
            rows.extend(run(m,stress))
        del m
    pd.DataFrame(rows).to_csv(OUT/"days.csv",index=False)
