# 离线复核 python Stragety/Impulse/Impulse_v216_swap.py。无实盘接口，见V216.md。
# 原105和补七在2026年6月9日十点510300十日跌超4%，高波动五股，持有12日，三日未确认维持半预算。
# 只置换空仓可用现金，保留25%单只买入上限、1%分钟参与、压力成本及两种一价撮合。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from balance_swap_core import opening,swap
from capital_window_core import POOLS,RULES
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v216"


def run(pool):
    m = load(pool,OUT).market
    balances = {(p,r):opening(p,r) for p in POOLS for r in RULES}
    starts = sorted(set(balances.values())|{30000.})
    return [swap(m,r,v,OUT,v==balances[pool,r]) for r in RULES for v in starts]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=2) as workers:
        items = [x for batch in workers.map(run,POOLS) for x in batch]
    table = pd.DataFrame([x[0] for x in items])
    numbers = pd.concat([x[1] for x in items],ignore_index=True)
    assert table.baseline.sum()==4 and not table.duplicated(["pool","rule","cash"]).any()
    assert len(numbers)==len(table)*5
    table.to_csv(OUT/"summary.csv",index=False)
    numbers.to_csv(OUT/"slots.csv",index=False)
    print(table[["pool","rule","cash","threshold","equal","short","bought","missing","pnl","end_pnl"]].to_string(index=False))
