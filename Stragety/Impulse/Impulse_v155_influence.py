# 离线归因 python Stragety/Impulse/Impulse_v155_influence.py。事后逐轮撤销试验，无实盘入口，见 V155.md。
# V81十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日，到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。纯退出卖窗60分钟。
# V154急跌半程宽基仍跌则第七日开始退出。逐次取消或只保留一次退出，比较全路径分钟回撤。
import numpy as np
import pandas as pd
from fixed_pool_core import decisions,simulate
from intraday_risk_core import account,drawdown,measure
from main_data import ROOT,times
from selection_core import market_cache,calendar,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v155"
SOURCE = ROOT/"v154"
FOCUS = "2026-07-09"


def trial(base,conditional,item,only):
    mask = (base.index>=item.first_exit)&(base.index<=item.end)
    assert sum(mask)==6 and conditional.loc[mask].eq("cash").all().all()
    assert base.loc[mask].ne("cash").all().all()
    prior = base if only else conditional
    changed = prior.copy()
    change = conditional if only else base
    changed.loc[mask,:] = change.loc[mask,:]
    assert changed.ne(prior).any(axis=1).tolist()==mask.tolist()
    return changed


def inputs(m,pool):
    plans,signals = decisions(m)
    events = pd.read_csv(SOURCE/(pool+"_decisions.csv"))
    assert events.day.tolist()==signals[signals["mode"]=="dip"].day.tolist()
    half = dict.fromkeys(plans.index,1.)
    conditional = plans.copy()
    for item in events.itertuples():
        i = m.days.get_loc(item.day)
        price = m.adjusted.iloc[i-1,0]*m.bars[i,30,0,3]/m.reference[i,0]
        assert abs(m.adjusted.iloc[i+5,0]/price-1-item.change)<1e-10
        assert bool(item.early)==(item.change < -1e-12)
        k = plans.index.get_loc(item.day)
        dates = plans.index[k:k+12]
        assert item.first_exit==str(dates[6].date()) and item.end==str(dates[-1].date())
        for d in dates:
            half[d] = .5
        if item.early:
            conditional.loc[dates[6:],:] = "cash"
    for suffix in ("","_half"):
        for rule,data in (("",plans),("_conditional",conditional)):
            old = pd.read_csv(SOURCE/(pool+suffix+rule+"_targets.csv"),dtype=str,index_col=0,parse_dates=True)
            assert data.index.equals(old.index) and data.values.tolist()==old.values.tolist()
    selected = events[events.early]
    assert len(selected)==11 and selected.complete.all() and selected.day.iloc[-1]==FOCUS
    return plans,conditional,half,selected


def reference(name,key):
    part = "strict/10/"+name+"/"+key+"/daily.csv"
    target = OUT/part
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes((SOURCE/part).read_bytes())
    return pd.read_csv(target,index_col="day")


def replay(m,cache,marks,days,grid,results,prior):
    pool = m.pool
    plans,conditional,half,events = inputs(m,pool)
    cut = int((plans.index.year<=2025).sum())
    for budget in ("full","half"):
        base = pool if budget=="full" else pool+"_half"
        limits = None if budget=="full" else half
        for stress in (True,False):
            key = str(int(stress))+"_long"
            full = reference(base,key)
            stopped = reference(base+"_conditional",key)
            original = prior.loc[(base,key)]
            shortened = prior.loc[(base+"_conditional",key)]
            for item in events.itertuples():
                for only in ([False,True] if item.day==FOCUS else [False]):
                    comparator = base if only else base+"_conditional"
                    control = full if only else stopped
                    action = "only" if only else "undo"
                    name = base+"_"+action+"_"+item.day.replace("-","")
                    targets = trial(plans,conditional,item,only)
                    targets.to_csv(OUT/(name+"_targets.csv"))
                    m.pool = name
                    row = simulate(m,targets,OUT,stress,"strict",10,baseline=comparator,limits=limits)
                    assert row["key"]==key
                    daily = pd.read_csv(OUT/"strict/10"/name/key/"daily.csv",index_col="day")
                    pd.testing.assert_frame_equal(daily.loc[:item.check],control.loc[:item.check],
                                                  check_dtype=False,rtol=0,atol=1e-7)
                    arrays,df = account(name,cache,marks,days,grid,OUT,key)
                    risk = measure(name,arrays,df,grid)
                    assert abs(risk["close_dd"]+row["dd"])<1e-8
                    end = daily.index.get_loc(item.end)+1
                    ratio = daily.nav/control.nav if only else control.nav/daily.nav
                    early = np.r_[30000.,arrays["nav"][:cut*241]]
                    if item.day==FOCUS:
                        unchanged = original if only else shortened
                        assert abs(early[-1]-unchanged.until_2025)<1e-5
                        assert abs(drawdown(early)[3]-unchanged.dd_2025)<1e-9
                    row.update(universe=pool,budget=budget,action=action,event=item.day,
                               exit_day=item.first_exit,comparison_end=daily.index[end],
                               local=ratio.iloc[end]-1,overall=ratio.iloc[-1]-1,
                               minute_dd=risk["minute_dd"],peak=risk["peak"],trough=risk["trough"],
                               dd_2025=drawdown(early)[3],until_2025=early[-1],
                               base_dd=original.minute_dd,conditional_dd=shortened.minute_dd,
                               base_final=original.final,conditional_final=shortened.final)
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
    assert len(marks)==len(cache)==148
    for c in marks:
        assert marks[c]["price"].shape==(len(days),241)
        assert np.array_equal(marks[c]["price"][:,-1],cache[c]["close"])
    print("coverage",len(cache),days[0],days[-1],flush=True)
    index = times(calendar())
    grid = index[index.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    prior = pd.read_csv(SOURCE/"results.csv").set_index(["pool","key"])
    assert len(prior)==36 and prior.index.is_unique
    output = []
    for k in keys:
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        replay(m,cache,marks,days,grid,output,prior)
        del m
    assert len(output)==144
