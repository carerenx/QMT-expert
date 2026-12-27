# 离线复核 python Stragety/Impulse/check_near167.py。无实盘入口，见 V167.md。
# 沿用V163全覆盖限额，V166压力账户3万、5万、10万元各增减1%，检查整手导致的路径变化。
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import pandas as pd
from capital_core import POOLS,replay
from main_data import ROOT

OUT = ROOT/"v167"
CENTERS = [30000,50000,100000]
NEAR = {cash*(100+direction)//100:cash for cash in CENTERS for direction in [-1,1]}
KEYS = ["pool","label","start","center"]


def pair(center,sides):
    ref = center[center.stress].copy()
    ref["center"] = ref.capital
    df = sides.copy()
    df["center"] = df.capital.map(NEAR)
    assert df.center.notna().all() and df.stress.all()
    assert not df.duplicated(KEYS+["capital"]).any()
    assert df.groupby(KEYS).size().eq(2).all() and len(df)==2*len(ref)
    values = ["gain","minute_dd","peak","lost","first_full","fee_rate","cagr","final"]
    check = ["first","last","first_event","events","target_days"]
    anchors = ref.set_index(KEYS)[values+check].add_prefix("ref_")
    paired = df.join(anchors,on=KEYS,validate="m:1")
    for name in check:
        assert paired[name].equals(paired["ref_"+name])
    for name in values:
        paired["delta_"+name] = paired[name]-paired["ref_"+name]
    paired["delta"] = paired.delta_gain.where(paired.label!="continuous",paired.delta_cagr)
    assert not paired.delta.isna().any()
    paired["magnitude"] = paired.delta.abs()
    paired["flip"] = paired.gain*paired.ref_gain<0
    paired["change_dd"] = paired.delta_minute_dd.abs()
    paired["change_lost"] = paired.delta_lost.abs()
    paired["change_first"] = paired.delta_first_full.abs()
    return paired


def largest(pairs):
    ordered = pairs.sort_values(KEYS+["magnitude","capital"])
    worst = ordered.drop_duplicates(KEYS,keep="last").set_index(KEYS).copy()
    for name in ("flip","change_dd","change_lost","change_first"):
        worst["any_"+name] = pairs.groupby(KEYS)[name].max()
    return worst.reset_index()


def summarize(worst):
    rows = []
    for (pool,center),g in worst[worst.label=="quarter"].groupby(["pool","center"]):
        assert len(g)==19
        x = g.loc[g.magnitude.idxmax()]
        rows.append(dict(pool=pool,center=center,median=g.magnitude.median(),maximum=x.magnitude,
                         start=x.start,side=x.capital,delta=x.delta,flips=g.any_flip.sum(),
                         max_dd=g.any_change_dd.max(),max_lost=g.any_change_lost.max(),
                         changed=(g.any_change_lost>0).sum(),first_changed=(g.any_change_first>0).sum()))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    job = partial(replay,root=OUT,amounts=sorted(NEAR),regular=False)
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(job,POOLS))==POOLS
    sides = pd.concat([pd.read_csv(OUT/p/"results.csv",dtype={"start":str}) for p in POOLS],ignore_index=True)
    center = pd.read_csv(ROOT/"v166/results.csv",dtype={"start":str})
    assert len(sides)==630 and len(center)==330
    pairs = pair(center,sides)
    pairs.to_csv(OUT/"pairs.csv",index=False)
    worst = largest(pairs)
    worst.to_csv(OUT/"worst.csv",index=False)
    table = summarize(worst)
    table.to_csv(OUT/"summary.csv",index=False)
    print(table.round(6).to_string(index=False))
