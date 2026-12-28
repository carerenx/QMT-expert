# 离线重放 python Stragety/Impulse/Impulse_v234_reset.py。无实盘，须已完成V193与V198，见V234.md。
# 各池在52个共同结清段分别从空仓5万元开始。10点510300十日跌超4%高波动五股12日，先半仓确认后追加。
# 否则三日涨超2.5%滞后动量五股3日。3至90元、有量、绝对涨跌低于9.3%、20日成交额中位过亿。
# 保持单只25%限额、1%分钟参与、压力费用、两种一价退出及已核新增股份限制。只比同段差额。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from block_reset_core import restart
from block_spread_core import comparisons
from capital_core import POOLS
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v234"


def run(pool):
    inputs = load(pool,OUT)
    rows = []
    for rule in ("strict","sell"):
        rows.extend(restart(inputs,rule,OUT))
        print(pool,rule,len(rows),flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        frame = pd.DataFrame([r for group in workers.map(run,POOLS) for r in group])
    assert len(frame)==520 and not frame.duplicated(["pool","rule","first"]).any()
    frame.to_csv(OUT/"blocks.csv",index=False)
    unclosed = frame.loc[~frame.flat]
    assert len(unclosed)==2 and unclosed.pool.eq("E").all()
    assert unclosed["first"].eq("2021-07-27").all() and unclosed.end.eq("2021-08-12").all()
    comparisons(frame[frame["first"]!="2021-07-27"],OUT/"matched51")
