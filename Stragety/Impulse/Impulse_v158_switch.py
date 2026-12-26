# 离线归因 python Stragety/Impulse/Impulse_v158_switch.py。无实盘入口，见 V158.md。
# 10点510300十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日，到期重评。
# 有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。先卖后买，纯退出最长60分钟。
# 急跌前三日半预算，第3日调整后宽基高于触发日10点则第4日补至等权。每次仅反转一轮判断。
import numpy as np
import pandas as pd
from main_data import ROOT,times
from fixed_pool_core import decisions,simulate
from intraday_risk_core import account,drawdown
from selection_core import market_cache,calendar,assemble_pool
from recovery_core import budgets
from validation_core import check_lock

OUT = ROOT/"v158"
BASE = ROOT/"v157"


def switch(limits,adds,event):
    changed = limits.copy()
    dates = adds.copy()
    assert event.confirmed==(event.refill in dates)
    dates.symmetric_difference_update({event.refill})
    affected = [d for d in limits if event.refill<=d<=event.end]
    assert len(affected)==(9 if event.complete else 4)
    for day in affected:
        assert limits[day]==(1. if event.confirmed else .5)
        changed[day] = .5 if event.confirmed else 1.
    return changed,dates


def baseline(name,key):
    part = "strict/10/"+name+"/"+key
    path = OUT/part
    path.mkdir(parents=True,exist_ok=True)
    (path/"daily.csv").write_bytes((BASE/part/"daily.csv").read_bytes())
    return {f:pd.read_csv(BASE/part/(f+".csv"),dtype={"code":str}) for f in ("daily","orders","fills")}


def prefix(tables,name,key,day):
    for file,prior in tables.items():
        col = "day" if file=="daily" else "date"
        frame = pd.read_csv(OUT/"strict/10"/name/key/(file+".csv"),dtype={"code":str})
        pd.testing.assert_frame_equal(prior[prior[col]<day],frame[frame[col]<day],rtol=0,atol=1e-7)


def replay(m,cache,marks,days,grid,prior,output):
    pool = m.pool
    plans,signals = decisions(m)
    arms,events = budgets(m,plans,signals)
    limits,adds = arms["confirmed"]
    name = pool+"_confirmed"
    old = pd.read_csv(BASE/(name+"_targets.csv"),index_col=0,dtype=str,parse_dates=True)
    assert plans.index.equals(old.index) and plans.values.tolist()==old.values.tolist()
    old_events = pd.read_csv(BASE/(pool+"_decisions.csv"),parse_dates=["asof","refill","end"])
    pd.testing.assert_frame_equal(old_events,events,rtol=0,atol=1e-12)
    assert len(events)==23 and events.complete.sum()==22 and len(adds)==11
    cut = int((plans.index.year<=2025).sum())
    for stress in (True,False):
        key = str(int(stress))+"_long"
        control = baseline(name,key)
        ref = prior.loc[(name,key)]
        for event in events.itertuples():
            variant = pool+"_flip_"+event.day.replace("-","")
            m.pool = variant
            changed,dates = switch(limits,adds,event)
            plans.to_csv(OUT/(variant+"_targets.csv"))
            row = simulate(m,plans,OUT,stress,"strict",10,baseline=name,limits=changed,add_days=dates)
            assert row["key"]==key
            prefix(control,variant,key,str(event.refill.date()))
            arrays,df = account(variant,cache,marks,days,grid,OUT,key)
            old_nav = control["daily"].nav.to_numpy()
            new_nav = df.close.to_numpy()
            relative = old_nav/new_nav if event.confirmed else new_nav/old_nav
            first = plans.index.get_loc(event.day)
            assert np.max(abs(relative[:first+3]-1))<1e-9
            assert event.refill==plans.index[first+3]
            assert abs(new_nav[-1]-row["final"])<1e-5
            assert abs(drawdown(np.r_[30000.,new_nav])[3]+row["dd"])<1e-9
            depth = drawdown(np.r_[30000.,arrays["nav"]])[3]
            row.update(universe=pool,event=event.day,asof=event.asof,refill=event.refill,
                       confirmed=event.confirmed,complete=event.complete,change=event.change,
                       day12=relative[first+11]-1 if event.complete else np.nan,
                       day13=relative[first+12]-1 if event.complete else np.nan,
                       end_effect=relative[-1]-1,minute_dd=depth,base_dd=ref.minute_dd,
                       base_final=ref.final,until_2025=new_nav[cut-1],
                       half_final=prior.loc[(pool+"_half",key),"final"],
                       fixed_dd=prior.loc[(pool+"_fixed",key),"minute_dd"])
            output.append(row)
        pd.DataFrame(output).to_csv(OUT/"results.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = pd.read_csv(BASE/"members.csv",dtype=str)
    codes = set(pools.stack().dropna())
    marks = {}
    cache,days = market_cache(codes,OUT,marks=marks)
    assert set(cache)==set(marks)==codes|{"510300"} and len(codes)==400
    for c in marks:
        assert marks[c]["price"].shape==(len(days),241)
        assert np.array_equal(marks[c]["price"][:,-1],cache[c]["close"])
    print("coverage",len(cache),days[0],days[-1],flush=True)
    index = times(calendar())
    grid = index[index.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    prior = pd.read_csv(BASE/"results.csv").set_index(["pool","key"])
    assert prior.index.is_unique and len(prior)==40
    output = []
    for k in pools:
        m = assemble_pool(k,pools[k].dropna().tolist(),cache,days)
        replay(m,cache,marks,days,grid,prior,output)
        del m
    assert len(output)==230
