# 离线复核 python Stragety/Impulse/check_pool142.py。核验V142信号、分年损益和重合度，见 V142.md。
from itertools import product
import numpy as np
import pandas as pd
from attribution_core import contributions
from main_data import ROOT
from selection_core import market_cache,assemble_pool,groups

OUT = ROOT/"v142"


def labels(plans,signals):
    assert signals.day.is_unique and signals.day.is_monotonic_increasing
    schedule = signals.set_index("day").to_dict("index")
    due = 0
    result = {}
    for day,row in plans.iterrows():
        if day in schedule:
            assert not due
            trigger = schedule.pop(day)
            mode = trigger["mode"]
            targets = trigger["picks"].split()
            assert len(set(targets))==len(targets)==5 and trigger["qualified"]>=5
            event = day
            due = {"dip":12,"jump":3}[mode]
        if not due:
            targets = []
            mode = "cash"
            event = None
        assert row.tolist()==(targets or ["cash"]*5)
        result[day] = dict(targets=targets,mode=mode,event=event)
        due = max(0,due-1)
    assert not schedule
    return result


def overlap(events,shared):
    a = events["original"]
    b = events["combined"]
    assert a[["day","mode"]].equals(b[["day","mode"]])
    t = a[["day","mode"]].copy()
    pairs = [(set(x.split()),set(y.split())) for x,y in zip(a.picks,b.picks,strict=True)]
    assert all((x & y)<=shared for x,y in pairs)
    t["matches"] = [len(x & y) for x,y in pairs]
    t["shared_old"] = [len(x & shared) for x,y in pairs]
    t["shared_new"] = [len(y & shared) for x,y in pairs]
    assert t.matches.equals(t[["shared_old","shared_new"]].min(axis=1))
    return t


def verify_scores():
    first = pd.read_csv(OUT/"scores.csv",dtype={"code":str},index_col="code")
    old = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str},index_col="code")
    assert len(first)==len(old)==271 and first.index.is_unique
    np.testing.assert_allclose(first,old.loc[first.index,first.columns],rtol=0,atol=1e-10)
    ranked = first.sort_index().sort_values("combined",ascending=False,kind="stable")
    pools = groups(ranked)
    saved = pd.read_csv(OUT/"members.csv",dtype=str)
    assert all(saved[k].dropna().tolist()==v for k,v in pools.items())
    return pools


def verify():
    pools = verify_scores()
    r = pd.read_csv(OUT/"results.csv")
    grid = set(product(pools,("1_long","0_long"),("strict","sell"),(1,10)))
    assert len(r)==40 and set(zip(r.pool,r.key,r.flat_rule,r.window))==grid
    events = {k:pd.read_csv(OUT/(k+"_signals.csv")) for k in pools}
    common = set(pools["shared"])
    pairs = overlap(events,common)
    pairs.to_csv(OUT/"overlap.csv",index=False)
    print(pd.crosstab(pairs["mode"],pairs.matches))
    cache,days = market_cache(pools["original"]+pools["combined"],OUT)
    rows = []
    for k,codes in pools.items():
        signals = events[k]
        assert len(signals)==60 and signals["mode"].value_counts().to_dict()=={"dip":23,"jump":37}
        assert set(signals.picks.str.split().explode())<=set(codes)
        plans = pd.read_csv(OUT/(k+"_targets.csv"),dtype=str,index_col=0)
        assert plans.iloc[:2].eq("cash").all().all()
        if k=="original":
            old = pd.read_csv(ROOT/"v81/A/base/targets.csv",index_col=0,dtype=str)
            assert plans.iloc[2:].equals(old.iloc[2:])
        schedule = labels(plans,signals)
        m = assemble_pool(k,codes,cache,days)
        for x in r[r.pool==k].itertuples():
            path = OUT/x.flat_rule/str(x.window)/k/x.key
            daily = pd.read_csv(path/"daily.csv",index_col="day")
            assert len(daily)==1355 and abs(daily.nav.iloc[-1]-x.final)<1e-6
            assert abs((daily.nav/daily.nav.cummax()-1).min()-x.dd)<1e-9
            fills = pd.read_csv(path/"fills.csv",dtype={"code":str})
            assert len(fills)==x.executions and abs(fills.fee.sum()-x.fees)<1e-6
            t = contributions(m,daily,fills,schedule)
            t["year"] = t.day.str[:4]
            t["group"] = np.where(t.code.isin(common),"shared","exclusive")
            a = t.groupby(["year","event","branch","group","code"],as_index=False)[["pnl","logpart","fee"]].sum()
            rows.append(a.assign(pool=k,key=x.key,rule=x.flat_rule,window=x.window))
        del m
    parts = pd.concat(rows,ignore_index=True)
    parts.to_csv(OUT/"parts.csv",index=False)
    main = parts[parts.pool.isin(["original","combined"])]
    by = ["key","rule","window","year","branch","group"]
    wide = main.groupby(by+["pool"]).logpart.sum().unstack("pool",fill_value=0.)
    wide["gap"] = wide.original-wide.combined
    wide.to_csv(OUT/"gaps.csv")
    print(wide.loc[("1_long","strict",10)].groupby(["branch","group"]).sum())
    print(len(r),r.attempts.sum(),r.executions.sum(),r.min_cash.min())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    verify()
