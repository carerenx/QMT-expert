# 离线核验 python Stragety/Impulse/check_switch158.py。逐轮复核对照及剔除单轮后的中位差，见 V158.md。
import numpy as np
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v158"
PRIOR = ROOT/"v157"


def summarize(group):
    rows = group[group.complete]
    confirmed = rows[rows.confirmed]
    other = rows[~rows.confirmed]
    assert len(confirmed)==10 and len(other)==12
    on = confirmed.day13.median()
    off = other.day13.median()
    effects = {}
    for item in rows.itertuples():
        left = confirmed[confirmed.event!=item.event]
        right = other[other.event!=item.event]
        effects[item.event] = left.day13.median()-right.day13.median()
    return dict(on=on,off=off,spread=on-off,day12=confirmed.day12.median()-other.day12.median(),
                min_drop=min(effects.values()),max_drop=max(effects.values()),
                reversals=sum(x<=0 for x in effects.values()),
                wins_on=int((confirmed.day13>0).sum()),wins_off=int((other.day13>0).sum()),
                mean_on=confirmed.day13.mean(),mean_off=other.day13.mean())


def audit():
    data = pd.read_csv(OUT/"results.csv")
    assert len(data)==230 and not data.duplicated(["pool","key"]).any()
    plans = pd.read_csv(PRIOR/"original_decisions.csv")
    stats = []
    for (universe,key),group in data.groupby(["universe","key"]):
        assert len(group)==23
        base = PRIOR/"strict/10"/(universe+"_confirmed")/key
        ledger = pd.read_csv(base/"daily.csv",index_col="day")
        for item in group.itertuples():
            decision = plans[plans.day==item.event].iloc[0]
            assert decision.confirmed==item.confirmed and decision.refill==item.refill
            assert decision.complete==item.complete
            path = OUT/"strict/10"/item.pool/key
            ledger2 = pd.read_csv(path/"daily.csv",index_col="day")
            assert ledger.index.equals(ledger2.index) and ledger.targets.equals(ledger2.targets)
            i = ledger.index.get_loc(item.event)
            assert ledger.index[i+3]==item.refill
            assert ledger.index[i+2]==item.asof
            early = ledger.loc[:item.asof]
            pd.testing.assert_frame_equal(early,ledger2.loc[:item.asof],rtol=0,atol=1e-7)
            more = ledger if item.confirmed else ledger2
            less = ledger2 if item.confirmed else ledger
            assert abs(item.end_effect-(more.nav.iloc[-1]/less.nav.iloc[-1]-1))<1e-9
            if item.complete:
                assert ledger.index[i+11]==decision.end
                for t,expected in ((11,item.day12),(12,item.day13)):
                    assert abs(more.nav.iloc[i+t]/less.nav.iloc[i+t]-1-expected)<1e-9
            else:
                assert len(ledger)-i==7 and np.isnan(item.day12) and np.isnan(item.day13)
        stats.append(dict(universe=universe,key=key,**summarize(group)))
    events = data.groupby(["event","confirmed","complete"],as_index=False).agg(
        n=("pool","size"),day12=("day12","median"),day13=("day13","median"),
        smallest=("day13","min"),largest=("day13","max"),end_effect=("end_effect","median"),
        better=("day13",lambda v:sum(v>0)),downside=("minute_dd","max"))
    assert len(events)==23 and events.n.eq(10).all()
    events.loc[~events.complete,"better"] = np.nan
    stats.append(dict(universe="all_events",key="median",**summarize(events)))
    pd.DataFrame(stats).to_csv(OUT/"summary.csv",index=False)
    events.to_csv(OUT/"events.csv",index=False)
    print("checked",len(data),"paths",len(events),"decisions")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    audit()
