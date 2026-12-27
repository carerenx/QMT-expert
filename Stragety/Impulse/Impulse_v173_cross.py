# 离线复核 python Stragety/Impulse/Impulse_v173_cross.py。无实盘入口，见V173.md。
# 10点宽基十日跌超4%优先选20日高波动五股持12日，三日涨超2.5%选滞后动量五股持3日。到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。交叉前段剔除名单与后段一价卖出假设。
# 急跌先半预算，第3日宽基收盘较首日10点转正则第4日差额追加，普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS,folder,compare
from contributor_core import fresh,selection,training
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,REFERENCES,load,exclude
from restart_core import case
from switch_core import combinations_of_switches,breakdown,cross

OUT = ROOT/"v173"


def simulate(inputs,rule,mask,absent):
    m = inputs.market
    variant,edits = exclude(inputs.experiment,inputs.ranking,absent)
    name = "s"+str(mask)
    row = case(m,variant,OUT/rule,name,CASH,"confirmed",add_days=inputs.adds,entry_cap=.25,flat_rule=rule)
    path = folder(OUT/rule,name,CASH,m.pool,row["key"])
    targets = variant[0].copy()
    targets.index = targets.index.strftime("%Y-%m-%d")
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,inputs.grid,path,targets,CASH)
    peak,trough,_,dd = drawdown(np.r_[CASH,arrays["nav"]])
    assert abs(ledger.close.iloc[-1]-row["final"])<1e-5 and dd>=-row["dd"]-1e-9
    for f in ("orders.csv","fills.csv"):
        assert not pd.read_csv(path/f,dtype={"code":str}).code.isin(absent).any()
    row.update(minute_dd=dd,mask_id=mask,excluded=" ".join(sorted(absent)),rule=rule,changed=len(edits))
    return row,path,edits


def run(pool):
    inputs = load(pool,OUT)
    lists = {r:set(selection(training(inputs,r))["low"]) for r in REFERENCES}
    tests = fresh(inputs)
    old = lists["strict"]
    new = lists["sell"]
    changes = sorted(old^new)
    options = combinations_of_switches(old,new)
    last = len(options)-1
    dest = OUT/"checks"/pool
    out = []
    differences = []
    edits = []
    endpoints = {}
    for rule in REFERENCES:
        gains = {}
        for mask,absent in options.items():
            row,path,steps = simulate(tests,rule,mask,absent)
            if absent==lists[rule]:
                compare(path,folder(ROOT/"v172"/rule,"low",CASH,pool,row["key"]))
            out.append(row)
            gains[mask] = row["gain"]
            if rule=="strict":
                edits.extend(dict(pool=pool,mask_id=mask,**x) for x in steps)
        endpoints[rule] = (gains[0],gains[last])
        for item in breakdown(changes,gains):
            code = item["code"]
            affected = []
            for day,order in tests.ranking.items():
                left = [c for c in order if c not in old][:5]
                right = [c for c in order if c not in old^{code}][:5]
                if left!=right:
                    affected.append(day)
            differences.append(dict(pool=pool,rule=rule,action="restore" if code in old else "remove",
                                    first=affected[0] if affected else "",events=len(affected),**item))
    pd.DataFrame(out).to_csv(dest/"results.csv",index=False)
    pd.DataFrame(edits).to_csv(dest/"edits.csv",index=False)
    return dict(pool=pool,**cross(endpoints)),differences


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        pairs = list(workers.map(run,POOLS))
    for filename in ("results.csv","edits.csv"):
        tables = [pd.read_csv(OUT/"checks"/k/filename,dtype=str) for k in POOLS]
        pd.concat(tables,ignore_index=True).to_csv(OUT/filename,index=False)
    stats = pd.DataFrame([p[0] for p in pairs])
    stats.to_csv(OUT/"summary.csv",index=False)
    detail = pd.DataFrame([entry for p in pairs for entry in p[1]])
    detail.to_csv(OUT/"parts.csv",index=False)
    print(stats.round(6).to_string(index=False))
