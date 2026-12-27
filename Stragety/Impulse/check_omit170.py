# 离线复核 python Stragety/Impulse/check_omit170.py。无实盘入口，见V170.md。
# 核对缺席名单、各次递补和每池两套成交的原始账户，计算最差影响与完整池随机参照。
import numpy as np
import pandas as pd
from main_data import ROOT
from capital_core import BASE,POOLS
from omission_core import REFERENCES

OUT = ROOT/"v170"


def verify_changes(edits,pool):
    table = pd.read_csv(ROOT/"v168/checks"/pool/"orders.csv",index_col="day")
    assert table.index.is_unique and len(table)==60
    assert len(edits)==300 and not edits.duplicated(["removed","day"]).any()
    assert set(edits.day)==set(table.index)
    for day,g in edits.groupby("day"):
        names = table.loc[day,"order"].split()
        assert set(g.removed)==set(names[:5])
        assert g.replacement.eq(names[5]).all()
        for row in g.itertuples():
            assert row.picks.split()==[c for c in names[:6] if c!=row.removed]
    return edits.groupby("removed").size()


def characterize(g,control,members,counts):
    assert set(g.excluded)==members and len(g)==len(members)
    assert g.changed.eq(g.excluded.map(counts).fillna(0)).all()
    assert g.replayed.eq(g.changed>0).all() and g.changed.eq(g.dip+g.jump).all()
    assert g.events.eq(60).all() and g.capital.eq(50000).all() and g.stress.all()
    assert g.first.eq("2021-01-04").all() and g["last"].eq("2026-08-06").all()
    base = control[control.rule=="original"].iloc[0]
    random = control[control.rule=="random"]
    assert len(random)==100
    threshold = random.cagr.quantile(.95)
    median = random.cagr.median()
    for metric in ("final","minute_dd","cagr","before","after","peak","lost","stranded"):
        assert np.allclose(g.loc[~g.replayed,metric],base[metric],atol=1e-7,rtol=0)
    assert np.allclose(g.relative,g.final/base.final-1,rtol=0,atol=1e-9)
    assert np.allclose(g.final/50000,(1+g.before)*(1+g.after),rtol=0,atol=1e-9)
    worst = g.loc[g.final.idxmin()]
    deepest = g.loc[g.minute_dd.idxmax()]
    return dict(members=len(g),changed=g.replayed.sum(),base=base.cagr,base_dd=base.minute_dd,
                random_median=median,p95=threshold,next5=control[control.rule=="next"].cagr.iloc[0],
                worst=worst.excluded,rounds=worst.changed,minimum=worst.cagr,relative=worst.relative,
                before=worst.before,after=worst.after,affected_dd=worst.minute_dd,
                under95=(g.cagr<=threshold).sum(),under_median=(g.cagr<=median).sum(),
                deepest=deepest.excluded,dd=deepest.minute_dd,peak=g.peak.max(),over=(g.peak>.30).sum(),
                below=(g.relative< -1e-9).sum(),above=(g.relative>1e-9).sum(),
                range_max=g.cagr.max(),worse10=(g.relative<-.10).sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    results = pd.read_csv(OUT/"results.csv",dtype={"start":str,"excluded":str})
    changes = pd.read_csv(OUT/"changes.csv",dtype={"removed":str,"replacement":str})
    pools = pd.read_csv(BASE/"members.csv",dtype=str)
    stats = []
    for pool in POOLS:
        counts = verify_changes(changes[changes.pool==pool],pool)
        for rule,root in REFERENCES.items():
            row = results[(results.pool==pool)&(results.flat_rule==rule)]
            control = pd.read_csv(root/"results.csv")
            stats.append(dict(pool=pool,rule=rule,**characterize(row,control[control.pool==pool],
                                                                set(pools[pool].dropna()),counts)))
    summary = pd.DataFrame(stats)
    assert len(results)==1144 and results.replayed.sum()==888
    summary.to_csv(OUT/"summary.csv",index=False)
    print(summary[["pool","rule","worst","minimum","p95","under95","deepest","dd"]].round(5).to_string(index=False))
