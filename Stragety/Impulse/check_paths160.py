# 离线验证 python Stragety/Impulse/check_paths160.py。核对全部次数分配并逐日复算30个非原分组，见 V160.md。
import numpy as np
import pandas as pd
from main_data import ROOT,times
from fixed_pool_core import decisions,simulate
from intraday_risk_core import account,drawdown
from selection_core import market_cache,calendar,assemble_pool

BASE = ROOT/"v157"
OUT = ROOT/"v160"
CHECK = OUT/"independent"


def budgets(index,events,pattern):
    limits = dict.fromkeys(index,1.)
    adds = set()
    assert pattern[0]=="s" and len(pattern)==23 and set(pattern[1:])=={"0","1"}
    for i,item in enumerate(events.itertuples()):
        k = index.get_loc(item.day)
        active = pattern[i+1]=="1" if item.complete else item.confirmed
        if active:
            adds.add(index[k+3])
        for d in index[k:k+(3 if active else 12)]:
            limits[d] = .5
    assert len(adds)==11
    return limits,adds


def audit(m,rows,marks,grid,cache):
    pool = m.pool
    plans,signals = decisions(m)
    events = pd.read_csv(BASE/(pool+"_decisions.csv"))
    assert signals[signals["mode"]=="dip"].day.tolist()==events.day.tolist()
    assert events.complete.tolist()==[True]*22+[False]
    reference = "s"+"".join(str(int(v)) for v in events.confirmed.iloc[:22])
    years = events.day.iloc[:22].str[:4]
    assert years.value_counts().sort_index().tolist()==[3,6,3,4,3,3]
    for stress in (True,False):
        group = rows[(rows.pool==pool)&(rows.stress==stress)].sort_values("pattern")
        assert len(group)==1080 and group.pattern.is_unique and group.days.eq(1355).all()
        assert group[group.actual].pattern.tolist()==[reference]
        assert group.additions.eq(11).all() and (group.cash>=-1e-5).all()
        assert group.pattern.str.fullmatch("s[01]{22}").all()
        first = 1
        for length,total in zip((3,6,3,4,3,3),(1,3,0,2,3,1),strict=True):
            assert group.pattern.str.slice(first,first+length).str.count("1").eq(total).all()
            first += length
        assert len(group.pattern.str.slice(0,20).unique())==360
        others = group[~group.actual]
        for j in (0,len(others)//2,len(others)-1):
            row = others.iloc[j]
            limits,adds = budgets(plans.index,events,row.pattern)
            name = pool+"_"+row.pattern
            m.pool = name
            plans.to_csv(CHECK/(name+"_targets.csv"))
            result = simulate(m,plans,CHECK,stress,"strict",10,baseline=name,limits=limits,add_days=adds)
            arrays,df = account(name,cache,marks,m.days,grid,CHECK,result["key"])
            all_nav = np.r_[30000.,arrays["nav"]]
            prefix = all_nav[:int((plans.index.year<=2025).sum())*241+1]
            assert abs(drawdown(all_nav)[3]-row.depth)<1e-9 and abs(row.close_depth+result["dd"])<1e-9
            assert abs(drawdown(prefix)[3]-row.early_depth)<1e-9 and abs(row.early-prefix[-1])<1e-5
            assert abs(row.nav-result["final"])<1e-5 and abs(row.fees-result["fees"])<1e-5
            assert row.fills==result["executions"] and row.orders==result["attempts"]
            assert row.stranded==result["stranded"]


def stats(group,pool,kind,cut):
    if cut:
        path = group.copy()
        path["prefix"] = path.pattern.str[:20]
        grouped = path.groupby("prefix")
        assert grouped.size().eq(3).all() and len(grouped)==360
        assert grouped.early.nunique().eq(1).all() and grouped.early_depth.nunique().eq(1).all()
        group = grouped.agg(actual=("actual","max"),nav=("early","first"),depth=("early_depth","first"))
    assert group.actual.sum()==1
    actual = group[group.actual].iloc[0]
    earns = group.nav>=actual.nav-1e-5
    safe = group.depth<=actual.depth+1e-9
    return dict(pool=pool,kind=kind,cut=cut,n=len(group),value=actual.nav,drawdown=actual.depth,
                median=group.nav.median(),median_dd=group.depth.median(),wealth=earns.sum(),
                lower_dd=safe.sum(),joint=(earns & safe).sum(),
                near_wealth=(abs(group.nav-actual.nav)<=1e-5).sum(),
                near_dd=(abs(group.depth-actual.depth)<=1e-9).sum())


def summarize(rows):
    assert len(rows)==10800 and rows.actual.sum()==10
    assert rows.groupby("pattern").size().eq(10).all()
    assert rows[rows.actual].pattern.nunique()==1
    reports = []
    for cut in (False,True):
        for (pool,stress),g in rows.groupby(["pool","stress"]):
            reports.append(stats(g,pool,"stress" if stress else "normal",cut))
        median = rows.groupby("pattern",as_index=False).agg(actual=("actual","max"),nav=("nav","median"),
                 depth=("depth","median"),early=("early","median"),early_depth=("early_depth","median"))
        reports.append(stats(median,"all","median",cut))
    return pd.DataFrame(reports)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    rows = pd.read_csv(OUT/"paths.csv")
    CHECK.mkdir(exist_ok=True,parents=True)
    pools = pd.read_csv(BASE/"members.csv",dtype=str)
    marks = {}
    cache,days = market_cache(set(pools.stack().dropna()),CHECK,marks=marks)
    assert len(cache)==401 and len(days)==1437
    clock = times(calendar())
    grid = clock[clock.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(days[days.year>=2021])
    for label in pools:
        m = assemble_pool(label,pools[label].dropna().tolist(),cache,days)
        audit(m,rows,marks,grid,cache)
        del m
    summarize(rows).to_csv(OUT/"summary.csv",index=False)
    print("verified",len(rows),"paths and 30 daily reruns")
