# 离线压力核验 python Stragety/Impulse/Impulse_v228_loss.py。无实盘入口，见V228.md。
# V193五万元双源压力模拟，两分钟前报价、余单最多后10根成交、明细再延两根。
# 逐条遗漏终态或成交，核对申报后第12根能否识别，以及在途时是否继续生成新意图。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from missing_receipt_core import checkpoints,missing_case
from omission_core import load
from paired_replay_core import simulate
from single_rejection_core import history

OUT = ROOT/"v228"


def run(pool):
    m = load(pool,OUT).market
    rows = []
    for rule in ("strict","sell"):
        with TemporaryDirectory(dir=OUT) as tmp:
            path = Path(tmp)/"account.db"
            frames = simulate(path,m,rule,"2021-01-06")
            for field,frame in frames.items():
                name = field+".csv"
                frame.to_csv(Path(tmp)/name,index=False)
                assert (Path(tmp)/name).read_bytes()==(ROOT/"v193"/pool/rule/name).read_bytes()
            evidence = history(path,frames)
            group = [missing_case(m,rule,initial,item,evidence) for initial,item in checkpoints(path)]
            assert len(group)==len(frames["orders"])+len(frames["fills"])
            assert sum(row["kind"]=="trade" for row in group)==len(frames["fills"])
            rows.extend(group)
            print(pool,rule,len(group),flush=True)
    return rows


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
