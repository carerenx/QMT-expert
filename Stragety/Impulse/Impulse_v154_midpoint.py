# 离线分钟复核 python Stragety/Impulse/Impulse_v154_midpoint.py。无实盘入口，见 V154.md。
# V81十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日。
# 10点有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。到期再评估。
# 急跌第六日510300收盘仍低于触发日10点调整值则第七日起退出，等原12日到期。不改变上涨分支。
# 对照持满和固定提前退出，V147先卖后买及纯退出60分钟，严格一价、余量再撮合10分钟。
import numpy as np
import pandas as pd
from fixed_pool_core import decisions,simulate
from intraday_risk_core import account,drawdown,measure
from main_data import ROOT,times
from selection_core import market_cache,calendar,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v154"
BASE = ROOT/"v147"


def index_change(m,day):
    i = m.days.get_loc(day)
    assert m.codes[0]=="510300" and i>0 and i+5<len(m.days)
    initial = m.bars[i,30,0,3]
    assert initial>0 and m.bars[i,30,0,4]>0
    factor = m.close[i,0]/initial
    for j in range(i+1,i+6):
        factor *= m.close[j,0]/m.reference[j,0]
    return float(factor-1)


def alternatives(m,plans,signals):
    fixed = plans.copy()
    conditional = plans.copy()
    half = dict.fromkeys(plans.index,1.)
    rows = []
    assert plans.index.is_unique and plans.index.is_monotonic_increasing
    for item in signals.itertuples():
        if item.mode!="dip":
            continue
        k = plans.index.get_loc(item.day)
        dates = plans.index[k:k+12]
        assert len(dates)>=7
        assert all(row==item.picks.split() for row in plans.loc[dates].values.tolist())
        for d in dates:
            half[d] = .5
        change = index_change(m,item.day)
        early = change < -1e-12
        fixed.loc[dates[6:],:] = "cash"
        if early:
            conditional.loc[dates[6:],:] = "cash"
        rows.append(dict(day=item.day,check=dates[5],first_exit=dates[6],end=dates[-1],
                         complete=len(dates)==12,change=change,early=early))
    return dict(base=plans,fixed=fixed,conditional=conditional),half,pd.DataFrame(rows)


def check_timing(m,table,arms,half):
    assert len(table)==23 and table.complete.sum()==22
    for item in table.itertuples():
        i = m.days.get_loc(item.day)
        assert item.check==m.days[i+5] and item.first_exit==m.days[i+6]
        ref = m.adjusted.iloc[i-1,0]*m.bars[i,30,0,3]/m.reference[i,0]
        assert abs(m.adjusted.iloc[i+5,0]/ref-1-item.change)<1e-10
    table = table.set_index("day")
    elapsed = 12
    early = False
    for d in arms["base"].index:
        key = str(d.date())
        if key in table.index:
            assert elapsed>=12
            elapsed = 0
            early = bool(table.loc[key,"early"])
        original = arms["base"].loc[d].tolist()
        assert half[d]==(.5 if elapsed<12 else 1.)
        for variant in ("fixed","conditional"):
            exit_now = 6<=elapsed<12 and (early or variant=="fixed")
            assert arms[variant].loc[d].tolist()==(["cash"]*5 if exit_now else original)
        elapsed += 1


def verify_baseline(name,key):
    for file in ("orders.csv","daily.csv","fills.csv"):
        part = "strict/10/"+name+"/"+key+"/"+file
        new = pd.read_csv(OUT/part,dtype={"code":str})
        old = pd.read_csv(BASE/part,dtype={"code":str})
        pd.testing.assert_frame_equal(new,old,rtol=0,atol=1e-7)


def replay(m,cache,marks,days,grid,all_rows):
    pool = m.pool
    plans,signals = decisions(m)
    prior = pd.read_csv(BASE/(pool+"_targets.csv"),index_col=0,dtype=str,parse_dates=True)
    assert prior.index.equals(plans.index) and prior.values.tolist()==plans.values.tolist()
    arms,half,events = alternatives(m,plans,signals)
    check_timing(m,events,arms,half)
    events.to_csv(OUT/(pool+"_decisions.csv"),index=False)
    cut = int((plans.index.year<=2025).sum())
    for budget in ("full","half"):
        limits = half if budget=="half" else None
        base = pool if limits is None else pool+"_half"
        for variant,targets in arms.items():
            name = base if variant=="base" else base+"_"+variant
            m.pool = name
            targets.to_csv(OUT/(name+"_targets.csv"))
            for stress in (True,False):
                row = simulate(m,targets,OUT,stress,"strict",10,baseline=base,limits=limits)
                if variant=="base":
                    verify_baseline(base,row["key"])
                arrays,df = account(name,cache,marks,days,grid,OUT,row["key"])
                risk = measure(name,arrays,df,grid)
                assert abs(row["dd"]+risk["close_dd"])<1e-9 and abs(row["final"]-risk["final"])<1e-5
                before = np.r_[30000.,arrays["nav"][:cut*241]]
                row.update(universe=pool,budget=budget,exit_rule=variant,minute_dd=risk["minute_dd"],
                           peak=risk["peak"],trough=risk["trough"],until_2025=before[-1],
                           dd_2025=drawdown(before)[3],days5=risk["days5"])
                all_rows.append(row)
                pd.DataFrame(all_rows).to_csv(OUT/"results.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = pd.read_csv(BASE/"members.csv",dtype=str)
    keys = ("original","combined","turn7")
    members = set().union(*(set(pools[k]) for k in keys))
    marks = {}
    cache,days = market_cache(members,OUT,marks=marks)
    assert len(marks)==len(cache)==148
    for c in marks:
        assert marks[c]["price"].shape==(len(days),241)
        assert np.array_equal(marks[c]["price"][:,-1],cache[c]["close"])
    print("coverage",len(cache),days[0],days[-1],flush=True)
    index = times(calendar())
    grid = index[index.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    output = []
    for k in keys:
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        replay(m,cache,marks,days,grid,output)
        del m
    assert len(output)==36
