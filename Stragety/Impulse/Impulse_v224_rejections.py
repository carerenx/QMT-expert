# 离线压力检查 python Stragety/Impulse/Impulse_v224_rejections.py。仅在模拟账本分支注入拒单，见V224.md。
# V193十点510300十日跌超4%取高波动五股12日，三日涨超2.5%取滞后动量五股3日，急跌先半仓。
# 五万元、单只25%、压力成交、纯退出60分钟。当前版复查拒单与零成交撤单，见V225.md，无真实交易。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import load
from paired_replay_core import simulate
from rejection_experiment_core import first_batches,branch

# Preserve the pre-protection V224 evidence. The current code runs the same experiment separately.
OUT = ROOT/"v224_current"


def run(pool):
    m = load(pool,OUT).market
    rows = []
    for rule in ("strict","sell"):
        with TemporaryDirectory(dir=OUT) as tmp:
            path = Path(tmp)/"account.db"
            frames = simulate(path,m,rule,"2021-01-06")
            for key,frame in frames.items():
                name = key+".csv"
                frame.to_csv(Path(tmp)/name,index=False)
                assert (Path(tmp)/name).read_bytes()==(ROOT/"v193"/pool/rule/name).read_bytes(),(pool,rule,key)
            orders = frames["orders"]
            first = orders.groupby(["date","side"]).minute.min()
            count = 0
            for state in first_batches(path):
                reject = branch(m,state,rule,"rejected")
                cancel = branch(m,state,rule,"canceled")
                assert first.at[(pd.Timestamp(reject["day"]),reject["side"])]==reject["first"]
                rows.extend([reject,cancel])
                count += 1
            assert count==len(first)
            print(pool,rule,count,flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.DataFrame([row for rows in workers.map(run,POOLS) for row in rows])
    keys = ["pool","rule","day","side"]
    assert not table.duplicated(keys+["terminal"]).any()
    table.to_csv(OUT/"branches.csv",index=False)
    summary = table.groupby(["terminal","rule","side"]).agg(
        batches=("day","size"),codes=("count","sum"),again=("retry","sum"),names=("distinct","sum"),
        requests=("repeat","sum"),other=("other","sum"),most=("most","max"),halt=("halt","sum"))
    summary.to_csv(OUT/"summary.csv")
    print(summary.to_string())
