# 离线模拟 python Stragety/Impulse/Impulse_v226_mixed.py。见V226.md，无实盘入口。
# 逐笔只拒首批中的一单，分别延迟1或2根。按V193持续接收其余成交和终态，停机后不增加任何委托。
# 以五万元压力模拟、25%单股限制、急跌先半仓及实际上市日为基准。只查未决、现金、持仓与可卖。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from mixed_path_core import collect

OUT = ROOT/"v226"


def run(pool):
    return collect(pool,OUT)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        data = pd.DataFrame([row for group in workers.map(run,POOLS) for row in group])
    keys = ["pool","rule","day","side","first","rejected"]
    reference = pd.read_csv(Path(__file__).with_name("V224_reference.csv"),dtype={"codes":str})
    reference["rejected"] = reference.codes.str.split()
    base = reference.explode("rejected").set_index(keys).sort_index()
    assert len(base)==6275 and len(data)==12550 and not data.unlocked.any()
    for lag in (1,2):
        group = data[data.lag==lag].set_index(keys).sort_index()
        assert group.index.equals(base.index) and group.batch.equals(base["count"])
    data["waiting"] = data.pending>0
    data["after"] = data.filled_at_or_after>0
    data["before"] = data.filled_before>0
    data.to_csv(OUT/"branches.csv",index=False)
    for label in ("pool","rule","mode","batch"):
        stats = data.groupby(["lag","side",label]).agg(
            n=("day","size"),pending=("waiting","sum"),cash=("cash_changed","sum"),
            position=("position_changed","sum"),delayed=("before","sum"),after=("after","sum"),
            median=("exposure","median"),maximum=("exposure","max"),wait=("wait","max"),extra=("extra","sum"))
        stats.to_csv(OUT/(label+".csv"))
        if label=="rule":
            print(stats.to_string())
