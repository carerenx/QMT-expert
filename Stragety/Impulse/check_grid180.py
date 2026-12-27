# 离线核验 python Stragety/Impulse/check_grid180.py。无实盘入口，见V180.md。
# 逐日核对两种首轮日历，最差收益差、最大回撤增量和最长提前窗口从真实首日直接复算。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS,folder
from fixed_pool_core import decisions
from main_data import ROOT
from omission_core import CASH,REFERENCES,load
from restart_core import window
from restart_signal_core import launch,confirmed,exercise
from start_grid_core import compare_slice

OUT = ROOT/"v180"


def statistics(sub):
    worst = sub.loc[sub.delta.idxmin()]
    risk = sub.loc[sub.delta_dd.idxmax()]
    return dict(n=len(sub),ahead=(sub.delta>1e-10).sum(),behind=(sub.delta< -1e-10).sum(),
                both=((sub.delta>1e-10)&(sub.delta_dd< -1e-10)).sum(),
                harmed=((sub.delta< -1e-10)&(sub.delta_dd>1e-10)).sum(),
                mean=sub.delta.mean(),median=sub.delta.median(),worst=worst["first"],min_delta=worst.delta,
                max_delta=sub.delta.max(),min_dd=sub.delta_dd.min(),max_dd=risk.delta_dd,risk=risk["first"],
                higher_dd=(sub.delta_dd>1e-10).sum(),wait_loss=(sub.wait_gain<0).sum(),
                reset_loss=(sub.reset_gain<0).sum(),to_loss=((sub.wait_gain>=0)&(sub.reset_gain<0)).sum(),
                to_profit=((sub.wait_gain<0)&(sub.reset_gain>=0)).sum())


def verify(pool):
    inputs = load(pool,OUT/"independent")
    m = inputs.market
    plans,signals = decisions(m)
    refs = pd.read_csv(ROOT/"v178/checks"/pool/"eligible.csv",dtype={"day":str,"picks":str})
    opportunities = {record["day"]:record for record in refs.to_dict("records")}
    df = pd.read_csv(OUT/"checks"/pool/"results.csv")
    index = plans.index
    names = index.strftime("%Y-%m-%d")
    results = []
    direct = []
    for rule in REFERENCES:
        g = df[df.rule==rule].sort_values("first")
        assert list(g["first"])==list(names[names<="2025-08-07"])
        assert np.allclose(g.delta,g.reset_gain-g.wait_gain,rtol=0,atol=1e-10)
        assert np.allclose(g.delta_dd,g.reset_dd-g.wait_dd,rtol=0,atol=1e-10)
        for r in g.itertuples():
            assert r.wait==next(x for x in signals.day if x>=r.first)
            assert r.reset==next(x for x in opportunities if x>=r.first)
            exclusive = pd.Timestamp(r.first)+pd.DateOffset(years=1)
            assert r.last==str(index[index<exclusive][-1].date())
            assert r.advance==index.get_loc(r.wait)-index.get_loc(r.reset)>=0
        same = g[g.advance==0]
        assert same[["delta","delta_dd","lost","fees","extra_adds","extra_events"]].eq(0).all().all()
        affected = g[g.advance>0]
        grouped = affected.drop_duplicates(["wait","reset"],keep="first")
        for label,table in (("all",g),("changed",affected),("grouped",grouped)):
            for part in ("all","dip","jump"):
                subset = table if part=="all" else table[table.branch==part]
                results.append(dict(pool=pool,rule=rule,scope=label,branch=part,**statistics(subset)))
        cases = {affected.delta.idxmin(),affected.delta.idxmax(),affected.delta_dd.idxmax(),
                 affected.advance.idxmax(),affected.reset_gain.idxmin(),affected.reset_dd.idxmax()}
        for sample in sorted(cases):
            item = affected.loc[sample]
            begin = pd.Timestamp(item["first"])
            end = pd.Timestamp(item["last"])+pd.Timedelta(days=1)
            old,_,_ = window(plans,signals,begin,end)
            inherited = signals[signals.day.isin(old.index.strftime("%Y-%m-%d"))]
            active,new = launch(old.index,opportunities,begin)
            for action,targets,events in (("wait",old,inherited),("reset",active,new)):
                variant,adds = confirmed(m,targets,events)
                label = item["first"]
                row,path,nav = exercise(inputs,variant,adds,OUT/"independent"/action,label,rule)
                first = item[action]
                assert row["first_event"]==first and nav.index[0]==label and nav.index[-1]==item["last"]
                assert abs(row["gain"]-item[action+"_gain"])<1e-9
                assert abs(row["minute_dd"]-item[action+"_dd"])<1e-9
                compare_slice(folder(OUT/rule,first,CASH,pool,row["key"]),path,first,item["last"])
                direct.append(dict(action=action,**row))
        print("verified",pool,rule,len(cases),flush=True)
    return results,direct


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        pairs = list(workers.map(verify,POOLS))
    pd.DataFrame([row for stats,_ in pairs for row in stats]).to_csv(OUT/"summary.csv",index=False)
    pd.DataFrame([row for _,direct in pairs for row in direct]).to_csv(OUT/"audit.csv",index=False)
