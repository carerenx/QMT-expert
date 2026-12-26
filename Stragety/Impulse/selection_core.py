"""Reproduce the pre-2021 V85 score and validate market coverage. See V142.md."""
from pathlib import Path
import numpy as np
import pandas as pd
import main_data as data
from historical_data import ROOT,DEST,SOURCES
from historical_core import START,END,audit_one,assemble

STRUCT = ["turnover","liquidity_rank","corr"]
BEHAV = ["trend","relative","breakout","rebound"]


def calendar():
    dates = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    assert dates.is_monotonic_increasing and dates.is_unique
    assert dates[0]==pd.Timestamp("2020-01-02") and dates[-1]==pd.Timestamp(END)
    return dates


def features_2020():
    dates = calendar()
    days = dates[dates.year==2020]
    assert len(days)==243 and days[-1]==pd.Timestamp("2020-12-31")
    amounts = {}
    changes = {}
    for day in days:
        date = day.strftime("%Y%m%d")
        frame = pd.read_parquet(DEST/"daily"/(date+".pq"),
                                columns=["ts_code","trade_date","amount","close","pre_close"])
        assert frame.trade_date.astype(str).eq(date).all()
        frame.index = frame.ts_code.str[:6]
        assert frame.index.is_unique and frame.amount.ge(0).all()
        amounts[date] = frame.amount
        changes[date] = frame.close/frame.pre_close-1
    daily = pd.DataFrame(amounts)
    values = daily[(daily.iloc[:,0]>0)&(daily.iloc[:,-1]>0)]
    eligible = values[values.index.map(data.primary)]
    assert len(eligible)==2860
    q = pd.DataFrame(dict(turnover=eligible.sum(axis=1)*.00001)).sort_index()
    q.index.name = "code"
    q = q.sort_values("turnover",ascending=False,kind="stable")
    index = (DEST/"csi.txt").read_text().split()
    assert len(set(index))==300
    sectors = pd.read_csv(ROOT/"industry72/industries.csv",dtype=str).set_index("code")
    q["industry"] = sectors.industry
    q["liquidity_rank"] = q.groupby("industry").turnover.rank(pct=True)
    r = pd.DataFrame(changes).reindex(q.index).T.iloc[1:].fillna(0.)
    assert r.shape==(242,2860) and np.isfinite(r.to_numpy()).all()
    wealth = (1+r).cumprod()
    q["corr"] = r.corrwith(r.mean(axis=1))
    q["trend"] = (wealth>wealth.rolling(20).mean()).iloc[19:].mean()
    growth = wealth.iloc[-1]-1
    q["relative"] = growth-growth.groupby(q.industry).transform("median")
    fwd = wealth.shift(-5)/wealth-1
    alpha = fwd.sub(fwd.mean(axis=1),axis=0)
    for field,condition in [("breakout",wealth>wealth.shift().rolling(20).max()),
                            ("rebound",wealth/wealth.shift(5)<.92)]:
        matches = alpha.where(condition)
        q[field] = matches.sum()/(5+matches.count())
    q["index300"] = q.index.isin(index)
    assert q[STRUCT+BEHAV].notna().all().all()
    return q


def score_2020(universe=None):
    if universe is None:
        universe = features_2020()
    q = universe.loc[universe.index300].drop(columns="index300").sort_index()
    assert len(q)==271 and q[STRUCT+BEHAV].notna().all().all()
    q["structure"] = q[STRUCT].rank(pct=True).mean(axis=1)
    q["behavior"] = q[BEHAV].rank(pct=True).mean(axis=1)
    q["combined"] = (q.structure+q.behavior)/2
    return q.sort_values("combined",ascending=False,kind="stable")


def groups(scores):
    combined = scores.index[:105].tolist()
    expected = pd.read_csv(ROOT/"v85/members.csv",dtype=str).combined.tolist()
    assert combined==expected
    original = pd.read_csv(ROOT/"v64/data/audit.csv",dtype={"code":str})
    old = set(original[original.accepted].code)-{"510300"}
    new = set(combined)
    assert len(old)==len(new)==105 and len(old & new)==68
    return dict(original=sorted(old),combined=sorted(new),shared=sorted(old&new),
                old_only=sorted(old-new),new_only=sorted(new-old))


def market_cache(codes,destination,marks=None):
    folders = {}
    for src in SOURCES+[DEST]:
        names = pd.read_csv(src/"data/audit.csv",dtype={"code":str}).code.tolist()[1:]
        for code in names:
            folders[code] = src/"raw"
    full = calendar()
    days = full[full>=START]
    assert len(days)==1437 and days[0]==pd.Timestamp(START)
    index = data.times(full)[-241*len(days):]
    rows = []
    cache = {}
    old = data.RAW
    try:
        for c in ["510300"]+sorted(set(codes)):
            values,summary = audit_one(c,folders.get(c),full,index,marks=marks)
            cache[c] = values
            rows.append(summary)
    finally:
        data.RAW = old
    result = pd.DataFrame(rows)
    result.to_csv(Path(destination)/"audit.csv",index=False)
    assert result.days.eq(len(days)).all() and result.reason.eq("").all()
    return cache,days


def assemble_pool(label,codes,cache,days):
    m = assemble(codes,cache,days,len(days))
    m.sell_tax = np.where(days<"2023-08-28",.001,.0005)
    m.pool = label
    return m
