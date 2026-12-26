# 离线复核 python Stragety/Impulse/check_launch161.py。启动窗口配对、过往目标隔离与缺仓复核，见 V161.md。
import numpy as np
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v161"
BASE = ROOT/"v157"


def compare(group):
    parts = {arm:df.set_index("start").sort_index() for arm,df in group.groupby("arm")}
    now = parts["confirmed"]
    half = parts["half"]
    fixed = parts["fixed"]
    assert len(parts)==4 and all(d.index.equals(now.index) and d.first_event.equals(now.first_event)
                                 for d in parts.values())
    ret = now.gain-half.gain
    risk = now.minute_dd-fixed.minute_dd
    same = now.adds.eq(0)
    assert (ret[same].abs()<1e-10).all()
    return dict(n=len(now),positive=int(now.gain.gt(0).sum()),median=now.gain.median(),
                worst=now.gain.min(),worst_start=now.gain.idxmin(),deep=now.minute_dd.max(),
                deep_start=now.minute_dd.idxmax(),delta=ret.median(),risk_delta=risk.median(),
                improved=int((ret>1e-10).sum()),tied=int((ret.abs()<1e-10).sum()),
                safer=int((risk< -1e-10).sum()),less_both=int(((ret>1e-10)&(risk< -1e-10)).sum()),
                zero_eligibility=int(same.sum()),empty=now["empty"].sum(),lost=now.lost.sum(),
                peak=now.peak_weight.max(),fees=now.fees.median(),targets=now.target_days.sum(),
                full_median=parts["full"].gain.median(),fixed_median=fixed.gain.median(),
                half_median=half.gain.median())


def audit():
    data = pd.read_csv(OUT/"results.csv",dtype={"start":str})
    assert len(data)==1200 and data.latest.sum()==60
    summary = []
    failures = []
    observed = 0
    for (pool,capital),group in data.groupby(["pool","capital"]):
        stats = compare(group[~group.latest])
        assert stats["n"]==19
        summary.append(dict(pool=pool,capital=capital,**stats))
        dates = pd.read_csv(BASE/(pool+"_decisions.csv"))
        for start,g in group.groupby("start"):
            assert len(g)==4
            target = pd.read_csv(OUT/pool/(start+"_targets.csv"),index_col=0,dtype=str)
            first = g.first_event.iloc[0]
            assert target.ne("cash").any(axis=1).idxmax()==first
            assert target.index.min()==g["first"].iloc[0] and target.index.max()==g["last"].iloc[0]
            expected = dates[(dates.day>=first)&(dates.refill<=target.index[-1])]
            root = OUT/"latest" if g.latest.iloc[0] else OUT
            base = root/start/str(capital)
            half = pd.read_csv(base/"half"/pool/"1_long/daily.csv",index_col="day")
            for x in g.itertuples():
                path = base/x.arm/pool/"1_long"
                ledger = pd.read_csv(path/"daily.csv",index_col="day")
                assert ledger.index.equals(target.index)
                assert ledger.targets.equals(target.ne("cash").sum(axis=1))
                assert (ledger[ledger.index<first].nav==float(capital)).all()
                assert abs(ledger.nav.iloc[-1]/capital-1-x.gain)<1e-9
                assert int(ledger.missing.sum())==x.lost and x.minute_dd>=-x.dd-1e-9
                if x.arm in ("fixed","confirmed"):
                    adds = expected if x.arm=="fixed" else expected[expected.confirmed]
                    assert x.adds==len(adds)
                    mask = ledger.index<adds.refill.min() if len(adds) else np.ones(len(ledger),dtype=bool)
                    pd.testing.assert_frame_equal(ledger[mask],half[mask],rtol=0,atol=1e-7)
                if x.arm=="confirmed" and x.empty:
                    absent = x.empty_days.split()
                    assert len(absent)==x.empty
                    for day in absent:
                        t = target.index.get_loc(day)
                        width = 12 if day in set(dates.day) else 3
                        days = ledger.iloc[t:t+width]
                        assert len(days)==width and days.missing.eq(5).all()
                        failures.append(dict(pool=pool,capital=capital,start=start,day=day,
                                             blocked=int(days.blocked.sum()),days=width,latest=x.latest))
                observed += 1
    assert observed==1200
    pd.DataFrame(summary).to_csv(OUT/"summary.csv",index=False)
    pd.DataFrame(failures).to_csv(OUT/"absent.csv",index=False)
    print("checked",observed,"paths",len(failures),"unfilled rounds across overlapping starts")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    audit()
