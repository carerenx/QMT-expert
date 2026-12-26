# 离线归因 python Stragety/Impulse/Impulse_v156_budget.py。无实盘入口，见 V156.md。
# V81十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日，到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿，先卖后买，纯退出最长60分钟。
# 急跌每轮半预算，只将一轮新买上限恢复为完整预算。另做仅2026-07-09减半的事后归因。
import numpy as np
import pandas as pd
from fixed_pool_core import decisions,simulate
from intraday_risk_core import account,drawdown,measure
from main_data import ROOT,times
from selection_core import market_cache,calendar,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v156"
PRIOR = ROOT/"v154"
FOCUS = "2026-07-09"


def schedule(index,signals):
    half = dict.fromkeys(index,1.)
    windows = {}
    for trigger in signals.itertuples():
        if trigger.mode!="dip":
            continue
        k = index.get_loc(trigger.day)
        dates = index[k:k+12]
        assert len(dates)>0 and all(half[d]==1. for d in dates)
        for d in dates:
            half[d] = .5
        windows[trigger.day] = dates
    return half,windows


def change(half,dates,only):
    previous = dict.fromkeys(half,1.) if only else half
    limits = previous.copy()
    for d in dates:
        limits[d] = .5 if only else 1.
    assert {d for d in limits if previous[d]!=limits[d]}==set(dates)
    return limits


def control(name,key):
    part = "strict/10/"+name+"/"+key
    folder = OUT/part
    folder.mkdir(parents=True,exist_ok=True)
    (folder/"daily.csv").write_bytes((PRIOR/part/"daily.csv").read_bytes())
    return {file:pd.read_csv(PRIOR/part/(file+".csv"),dtype={"code":str})
            for file in ("daily","orders","fills")}


def verify_prefix(previous,folder,day):
    for file,prior in previous.items():
        current = pd.read_csv(folder/(file+".csv"),dtype={"code":str})
        flag = "day" if file=="daily" else "date"
        pd.testing.assert_frame_equal(prior[prior[flag]<day],current[current[flag]<day],
                                      check_dtype=False,rtol=0,atol=1e-7)


def replay(m,cache,marks,days,grid,prior,results):
    pool = m.pool
    plans,signals = decisions(m)
    half,windows = schedule(plans.index,signals)
    assert len(windows)==23 and sum(len(d)==12 for d in windows.values())==22
    assert len(windows["2026-07-29"])==7
    for suffix in ("","_half"):
        old = pd.read_csv(PRIOR/(pool+suffix+"_targets.csv"),dtype=str,index_col=0,parse_dates=True)
        assert plans.index.equals(old.index) and plans.values.tolist()==old.values.tolist()
    cut = int((plans.index.year<=2025).sum())
    for stress in (True,False):
        key = str(int(stress))+"_long"
        full = prior.loc[(pool,key)]
        reduced = prior.loc[(pool+"_half",key)]
        base = control(pool,key)
        limited = control(pool+"_half",key)
        for day,dates in windows.items():
            for only in ([False,True] if day==FOCUS else [False]):
                action = "only" if only else "restore"
                name = pool+"_"+action+"_"+day.replace("-","")
                previous = base if only else limited
                comparator = pool if only else pool+"_half"
                budget = change(half,dates,only)
                plans.to_csv(OUT/(name+"_targets.csv"))
                m.pool = name
                row = simulate(m,plans,OUT,stress,"strict",10,baseline=comparator,limits=budget)
                assert row["key"]==key
                verify_prefix(previous,OUT/"strict/10"/name/key,day)
                arrays,df = account(name,cache,marks,days,grid,OUT,key)
                risk = measure(name,arrays,df,grid)
                assert abs(risk["close_dd"]+row["dd"])<1e-9 and abs(risk["final"]-row["final"])<1e-5
                before = np.r_[30000.,arrays["nav"][:cut*241]]
                pre_dd = drawdown(before)[3]
                if day>="2026-01-01":
                    match = full if only else reduced
                    assert abs(pre_dd-match.dd_2025)<1e-9 and abs(before[-1]-match.until_2025)<1e-5
                idx = plans.index.get_loc(day)
                complete = idx+12<len(plans)
                prev = previous["daily"].nav.to_numpy()
                curr = df.close.to_numpy()
                effect = curr/prev if only else prev/curr
                assert np.max(abs(effect[:idx]-1))<1e-9
                row.update(universe=pool,action=action,event=day,days_changed=len(dates),
                           complete=complete,day13=effect[idx+12]-1 if complete else np.nan,
                           end_effect=effect[-1]-1,minute_dd=risk["minute_dd"],
                           peak=risk["peak"],trough=risk["trough"],dd_2025=pre_dd,
                           until_2025=before[-1],base_dd=full.minute_dd,half_dd=reduced.minute_dd,
                           base_final=full.final,half_final=reduced.final,base_pre_dd=full.dd_2025,
                           half_pre_dd=reduced.dd_2025,dd_left=full.minute_dd-risk["minute_dd"])
                results.append(row)
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = pd.read_csv(ROOT/"v147/members.csv",dtype=str)
    keys = ("original","combined","turn7")
    members = set().union(*(set(pools[k]) for k in keys))
    marks = {}
    cache,days = market_cache(members,OUT,marks=marks)
    assert set(cache)==set(marks)==members|{"510300"} and len(cache)==148
    for c in marks:
        assert marks[c]["price"].shape==(len(days),241)
        assert np.array_equal(marks[c]["price"][:,-1],cache[c]["close"])
    print("coverage",len(cache),days[0],days[-1],flush=True)
    index = times(calendar())
    grid = index[index.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    prior = pd.read_csv(PRIOR/"results.csv").set_index(["pool","key"])
    assert len(prior)==36 and prior.index.is_unique
    output = []
    for k in keys:
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        replay(m,cache,marks,days,grid,prior,output)
        del m
    assert len(output)==144
