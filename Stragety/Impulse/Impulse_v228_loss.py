# 离线压力核验 python Stragety/Impulse/Impulse_v228_loss.py。无实盘入口，旧版见V228.md，当前版见V229.md。
# V193五万元双源压力模拟，两分钟前报价、余单最多后10根成交、明细再延两根。
# 逐条遗漏终态或成交，核对申报后第12根能否识别，以及在途时是否继续生成新意图。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from loss_path_core import collect

OUT = ROOT/"v228_current"


def run(pool):
    return collect(pool,OUT)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        data = pd.DataFrame([r for part in workers.map(run,POOLS) for r in part])
    assert not data.duplicated(["pool","rule","day","key","trade_id"]).any()
    data.to_csv(OUT/"branches.csv",index=False)
    table = data.groupby(["side","kind"]).agg(n=("key","size"),halt=("halt","sum"),
                    before=("earlier","sum"),after=("after","sum"),max_cost=("missing_cost","max"),
                    min_cost=("missing_cost","min"))
    table.to_csv(OUT/"summary.csv")
    print(table.to_string())
