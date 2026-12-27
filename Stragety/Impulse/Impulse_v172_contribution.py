# 离线检查 python Stragety/Impulse/Impulse_v172_contribution.py。无实盘入口，见V172.md。
# 10点宽基十日跌超4%优先选20日高波动五股持12日，三日涨超2.5%选滞后动量五股持3日，到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。按2021至2023末单股缺席损益排序。
# 2024空仓重启，逐只和两端各五只缺席。急跌先半预算，第3日收盘较首日10点转正则第4日差额追加。
# 普通新买限25%，纯退出最多60分钟。见V172.md的重启对照和风险说明。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS,folder
from contributor_core import training,selection,fresh
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,REFERENCES,exclude,load,prefix
from restart_core import case

OUT = ROOT/"v172"


def replay(inputs,rule,name,drops,base,frames):
    m = inputs.market
    variant,edits = exclude(inputs.experiment,inputs.ranking,drops)
    if not drops or edits:
        row = case(m,variant,OUT/rule,name,CASH,"confirmed",add_days=inputs.adds,entry_cap=.25,flat_rule=rule)
        path = folder(OUT/rule,name,CASH,m.pool,row["key"])
        targets = variant[0].copy()
        targets.index = targets.index.strftime("%Y-%m-%d")
        arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,inputs.grid,path,targets,CASH)
        peak,trough,_,dd = drawdown(np.r_[CASH,arrays["nav"]])
        assert abs(ledger.close.iloc[-1]-row["final"])<1e-5 and dd>=-row["dd"]-1e-9
        row.update(minute_dd=dd,peak=(arrays["largest"]/arrays["nav"]).max())
        if edits:
            prefix(path,frames,edits[0]["day"],drops)
        else:
            for f in ("orders.csv","daily.csv","fills.csv"):
                frames[f] = pd.read_csv(path/f,dtype={"code":str})
    else:
        assert variant[0].equals(inputs.experiment[0])
        row = base.copy()
    row.update(start=name,excluded=" ".join(sorted(drops)),flat_rule=rule,changed=len(edits),
               replaced=sum(len(e["removed"].split()) for e in edits),replayed=not drops or bool(edits),
               later_score=base["final"]/row["final"]-1 if base else 0.)
    return row


def run(pool):
    inputs = load(pool,OUT)
    dest = OUT/"checks"/pool
    training_sets = {rule:training(inputs,rule) for rule in REFERENCES}
    exclusions = {rule:selection(frame) for rule,frame in training_sets.items()}
    pd.concat(list(training_sets.values())).to_csv(dest/"training.csv",index=False)
    tests = fresh(inputs)
    results = []
    for rule in REFERENCES:
        frames = {}
        base = replay(tests,rule,"base",set(),None,frames)
        results.append(base)
        for name,group in exclusions[rule].items():
            results.append(replay(tests,rule,name,set(group),base,frames))
        for code in training_sets[rule].code:
            results.append(replay(tests,rule,code,{code},base,frames))
        print("verified",pool,rule,len(results),flush=True)
    pd.DataFrame(results).to_csv(dest/"results.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","training"):
        filename = name+".csv"
        parts = [pd.read_csv(OUT/"checks"/p/filename,dtype=str) for p in POOLS]
        table = pd.concat(parts,ignore_index=True)
        assert len(table)==(1174 if name=="results" else 1144)
        table.to_csv(OUT/filename,index=False)
