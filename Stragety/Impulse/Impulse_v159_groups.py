# 离线归因 python Stragety/Impulse/Impulse_v159_groups.py。只枚举V158完整轮次的标签，无实盘入口，见 V159.md。
# V157十日跌超4%取高波动五股持12日，急跌前三日半预算，宽基三日转正后第4日加仓。
# 不改变申报成交。保持原加仓次数或各年加仓次数，比较第13日权益变化的组间中位数差。
from itertools import combinations,product,islice
from math import comb,prod
import numpy as np
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v159"


def assignments(years,flags,annual):
    if not annual:
        count = int(flags.sum())
        return comb(len(flags),count),combinations(range(len(flags)),count)
    groups = []
    expected = []
    for year in sorted(set(years)):
        index = np.flatnonzero(years==year)
        count = int(flags[index].sum())
        groups.append(combinations(index.tolist(),count))
        expected.append(comb(len(index),count))
    stream = (sum(picks,()) for picks in product(*groups))
    return prod(expected),stream


def compare(values,years,flags,annual):
    assert values.shape==years.shape==flags.shape and flags.dtype==bool
    assert flags.any() and not flags.all() and np.isfinite(values).all()
    n = len(values)
    yes = int(flags.sum())
    no = n-yes
    expected,stream = assignments(years,flags,annual)
    observed = np.median(values[flags])-np.median(values[~flags])
    mean = values[flags].mean()-values[~flags].mean()
    results = []
    matches = 0
    while True:
        block = list(islice(stream,16384))
        if not block:
            break
        indexes = np.asarray(block,dtype=int)
        mask = np.zeros((len(block),n),dtype=bool)
        mask[np.arange(len(block))[:,None],indexes] = True
        assert (mask.sum(axis=1)==yes).all()
        matches += int((mask==flags).all(axis=1).sum())
        cols = np.broadcast_to(values,mask.shape)
        a = cols[mask].reshape(-1,yes)
        b = cols[~mask].reshape(-1,no)
        medians = np.median(a,axis=1)-np.median(b,axis=1)
        means = a.mean(axis=1)-b.mean(axis=1)
        results.append(np.column_stack((medians,means)))
    groups = np.concatenate(results)
    assert len(groups)==expected and matches==1
    hits = int((groups[:,0]>=observed-1e-12).sum())
    mean_hits = int((groups[:,1]>=mean-1e-12).sum())
    return dict(annual=annual,events=n,selected=yes,total=expected,observed=observed,
                hits=hits,share=hits/expected,mean=mean,mean_hits=mean_hits,mean_share=mean_hits/expected,
                ties=int((np.abs(groups[:,0]-observed)<=1e-12).sum()),
                median=np.median(groups[:,0]),p95=np.quantile(groups[:,0],.95))


def run():
    OUT.mkdir(exist_ok=True,parents=True)
    raw = pd.read_csv(ROOT/"v158/results.csv")
    assert len(raw)==230 and not raw.duplicated(["event","universe","key"]).any()
    full = raw[raw.complete]
    event = full.groupby("event").agg(day12=("day12","median"),day13=("day13","median"),
                                     confirmed=("confirmed","first"),n=("confirmed","size"))
    assert len(event)==22 and event.n.eq(10).all()
    assert full.groupby("event").confirmed.nunique().eq(1).all()
    previous = pd.read_csv(ROOT/"v158/events.csv").set_index("event").loc[event.index]
    np.testing.assert_allclose(event[["day12","day13"]],previous[["day12","day13"]],rtol=0,atol=1e-12)
    for k in ("original","E","F"):
        path = full[(full.universe==k)&(full.key=="1_long")].set_index("event")
        event[k] = path.day13
        assert event[k].notna().all()
    assert event.confirmed.sum()==10
    event.to_csv(OUT/"inputs.csv")
    rows = []
    for field in ("day13","day12","original","E","F","through2025"):
        selected = event if field!="through2025" else event.loc[:"2025-12-31"]
        values = selected["day13" if field=="through2025" else field].to_numpy()
        years = pd.to_datetime(selected.index).year.to_numpy()
        flags = selected.confirmed.to_numpy()
        assert years.min()>=2021
        for annual in (False,True):
            row = compare(values,years,flags,annual)
            row["field"] = field
            rows.append(row)
            print(field,annual,row["hits"],row["total"],flush=True)
    pd.DataFrame(rows).to_csv(OUT/"groups.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    run()
