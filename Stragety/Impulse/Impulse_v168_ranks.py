# 离线分钟对照 python Stragety/Impulse/Impulse_v168_ranks.py。无实盘入口，见V168.md。
# 追加 --sell 单独运行V169上涨一价可卖对照，见V169.md。
# 10点十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日。到期再评。
# 有量、3至90元、涨跌绝对值低于9.3%、前20日成交额中位至少1亿。同一日历比较前五、次五与随机五只。
# 急跌先半预算，第三日宽基收盘相对触发日10点转正则第四日按差额追加。普通新买限25%，纯退出最多60分钟。
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import numpy as np
import pandas as pd
from capital_core import POOLS,BASE,sample,folder,compare
from fixed_pool_core import decisions
from intraday_risk_core import account_window,drawdown
from main_data import ROOT,times
from rank_control_core import orders,alternate
from restart_core import case
from selection_core import calendar,market_cache,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v168"
CASH = 50000
TRIALS = 100


def simulate(m,experiment,adds,path,cache,marks,days,grid,root,flat_rule):
    row = case(m,experiment,root,path,CASH,"confirmed",add_days=adds,entry_cap=.25,flat_rule=flat_rule)
    dest = folder(root,path,CASH,m.pool,row["key"])
    targets = experiment[0].copy()
    targets.index = targets.index.strftime("%Y-%m-%d")
    arrays,ledger = account_window(m.pool,cache,marks,days,grid,dest,targets,CASH)
    nav = np.r_[CASH,arrays["nav"]]
    dd = drawdown(nav)[3]
    assert abs(nav[-1]-row["final"])<1e-5 and dd>=-row["dd"]-1e-9
    largest = arrays["largest"]/arrays["nav"]
    assert abs(largest[240::241].max()-row["single_peak"])<1e-8
    cut = int((experiment[0].index.year<=2023).sum())
    mid = ledger.close.iloc[cut-1]
    row.update(minute_dd=dd,peak=largest.max(),before=mid/CASH-1,after=nav[-1]/mid-1,
               early_dd=drawdown(nav[:1+cut*241])[3],late_dd=drawdown(nav[cut*241:])[3])
    if path=="original" and flat_rule=="strict":
        compare(dest,folder(ROOT/"v166","20210104",CASH,m.pool,row["key"]))
    return row


def run(pool,root,flat_rule):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    directory = root/"checks"/pool
    directory.mkdir(exist_ok=True,parents=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(members),directory,marks)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}==set(marks)
    m = assemble_pool(pool,members,cache,days)
    plans,signals = decisions(m)
    experiment,targets,adds = sample(m,plans,signals,"20210104","continuous")
    assert len(adds)==11 and len(signals)==60
    grid = times(calendar())[-len(plans)*241:].to_numpy().reshape(-1,241)
    rankings = orders(m,signals)
    pd.DataFrame([dict(day=d,order=" ".join(names)) for d,names in rankings.items()]).to_csv(
        directory/"orders.csv",index=False)
    schedule = [(name,0) for name in ["original","next","dip","jump"]]
    schedule.extend(("random",j) for j in range(TRIALS))
    results = []
    picks = []
    for rule,trial in schedule:
        path = rule if rule!="random" else f"r{trial:03d}"
        variant,choices = alternate(experiment,rankings,rule,POOLS.index(pool),trial)
        row = simulate(m,variant,adds,path,cache,marks,days,grid,root,flat_rule)
        row.update(rule=rule,trial=trial)
        results.append(row)
        picks.extend(dict(pool=pool,path=path,**item) for item in choices)
        if len(results)%10==0 or len(results)==len(schedule):
            pd.DataFrame(results).to_csv(directory/"results.csv",index=False)
            pd.DataFrame(picks).to_csv(directory/"picks.csv",index=False)
            print("checked",pool,len(results),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--sell",action="store_true")
    sell = parser.parse_args().sell
    root = ROOT/"v169" if sell else OUT
    job = partial(run,root=root,flat_rule="sell" if sell else "strict")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(job,POOLS))==POOLS
    for name in ("results","picks"):
        tables = [pd.read_csv(root/"checks"/k/(name+".csv")) for k in POOLS]
        table = pd.concat(tables,ignore_index=True)
        assert len(table)==len(POOLS)*(TRIALS+4)*(1 if name=="results" else 60)
        table.to_csv(root/(name+".csv"),index=False)
