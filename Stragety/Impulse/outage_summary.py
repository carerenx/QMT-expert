# 离线汇总 python Stragety/Impulse/outage_summary.py。仅V123逐次故障结果，见V123.md。
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v123"


def summarize(data):
    keys = ["stress","policy","day","mode"]
    assert len(data)==2160 and not data.duplicated(keys+["pool"]).any()
    assert data.groupby(keys).pool.nunique().eq(6).all()
    assert data.groupby("day")["mode"].nunique().eq(1).all()
    assert data.groupby("day").size().eq(36).all()
    assert data.groupby(["pool","day","stress"]).day1.nunique().eq(1).all()
    assert data.cycle.notna().equals(data.complete)
    assert data.loc[~data.complete,"day"].unique().tolist()==["2026-07-29"]
    assert data.groupby("day").horizon20.count().isin([0,36]).all()
    rows = []
    for horizon in ("cycle","horizon20"):
        clean = data.dropna(subset=[horizon])
        by_day = clean.groupby(keys,as_index=False)[horizon].mean()
        by_day.to_csv(OUT/(horizon+"_dates.csv"),index=False)
        pair = by_day.pivot(index=["stress","day","mode"],columns="policy",values=horizon)
        for (stress,mode),g in pair.groupby(level=["stress","mode"]):
            for policy in ("skip","confirm","retry"):
                x = g[policy]
                years = x.index.get_level_values("day").str[:4]
                leave_year = [x[years!=year].mean() for year in sorted(set(years))]
                rows.append(dict(omit_year_low=min(leave_year),omit_year_high=max(leave_year),
                                 tail3=x.nsmallest(3).mean(),horizon=horizon,stress=stress,mode=mode,policy=policy,days=len(x),mean=x.mean(),
                                 median=x.median(),worst=x.min(),worst_date=x.idxmin()[1],best=x.max(),
                                 negative=int((x<0).sum()),better_skip=int((x>g.skip).sum()),
                                 better_retry=int((x>g.retry).sum()),without_worst=x.drop(x.idxmin()).mean()))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    result = summarize(pd.read_csv(OUT/"events.csv"))
    result.to_csv(OUT/"summary.csv",index=False)
    print(result.round(5).to_string(index=False))
