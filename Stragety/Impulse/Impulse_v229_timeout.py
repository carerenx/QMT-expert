# 离线核验 python Stragety/Impulse/Impulse_v229_timeout.py。无实盘，见V229.md。异常账本复核见V225。
# 模拟余量最多成交至后第10根，明细再延2根。收到第12根回报后仍未结清则禁止本批和以后新增请求。
# 逐笔漏掉终态或成交，独立只读补齐。未修改原双源入选、仓位、预算、费用或信号计时。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from loss_path_core import collect
from loss_review_core import reconcile_missing

OUT = ROOT/"v229"


def run(pool):
    return collect(pool,OUT,reconcile_missing)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        data = pd.DataFrame([r for part in workers.map(run,POOLS) for r in part])
    keys = ["pool","rule","day","key","trade_id"]
    assert not data.duplicated(keys).any() and len(data)==18554 and data.halt.all()
    assert data.after.eq(0).all()
    data.to_csv(OUT/"branches.csv",index=False)
    summary = data.groupby(["side","kind"]).agg(n=("key","size"),halt=("halt","sum"),
                    before=("earlier","sum"),after=("after","sum"),max_cost=("missing_cost","max"),
                    min_cost=("missing_cost","min"))
    old = pd.read_csv(Path(__file__).with_name("V228_summary.csv"),index_col=["side","kind"],float_precision="round_trip")
    unchanged = ["n","before","max_cost","min_cost"]
    pd.testing.assert_frame_equal(summary[unchanged],old[unchanged],check_exact=True)
    summary.to_csv(OUT/"summary.csv")
    print(summary.to_string())
