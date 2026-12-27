# 离线核验 python Stragety/Impulse/check_matched171.py。无实盘入口，见V171.md。
# 对照完整池的合格顺序和原抽样，逐日检查排除、排序及补位。统计同一缺席条件下的年化与分钟回撤。
import numpy as np
import pandas as pd
from main_data import ROOT
from capital_core import POOLS
from omission_core import REFERENCES

OUT = ROOT/"v171"


def audit(order,prior,code,path,chosen):
    eligible = [c for c in order if c!=code]
    assert len(chosen)==len(set(chosen))==5 and set(chosen)<=set(eligible)
    assert chosen==[c for c in eligible if c in chosen]
    if path=="top":
        assert prior==order[:5] and chosen==eligible[:5]
    elif path=="next":
        assert prior==order[5:10] and chosen==eligible[5:10]
    elif code in prior:
        assert set(prior)-set(chosen)=={code} and len(set(chosen)-set(prior))==1
    else:
        assert prior==chosen
    return len(eligible)


def group(pool,rule,rows,choices,worst):
    code = worst.excluded
    assert len(rows)==102 and rows.index.is_unique and rows.excluded.eq(code).all()
    assert rows.events.eq(60).all() and rows.stress.all() and rows.capital.eq(50000).all()
    assert rows["first"].eq("2021-01-04").all() and rows["last"].eq("2026-08-06").all()
    assert np.allclose(rows.final/50000,(1+rows.before)*(1+rows.after),rtol=0,atol=1e-9)
    source = REFERENCES[rule]/"checks"/pool
    order = pd.read_csv(source/"orders.csv",index_col="day").order.str.split().to_dict()
    raw = pd.read_csv(source/"picks.csv").set_index(["path","day"])
    old = pd.read_csv(source/"results.csv",index_col="start").rename(index={"original":"top"})
    assert np.allclose(rows.previous,old.loc[rows.index,"cagr"],rtol=0,atol=1e-10)
    assert np.allclose(rows.delta,rows.cagr-rows.previous,rtol=0,atol=1e-10)
    assert len(choices)==6120 and choices.excluded.eq(code).all()
    assert choices.groupby("path").day.nunique().eq(60).all() and set(choices.path)==set(rows.index)
    assert rows.changed.eq(choices.groupby("path").changed.sum().reindex(rows.index)).all()
    for entry in choices.itertuples():
        name = "original" if entry.path=="top" else entry.path
        previous = raw.loc[(name,entry.day)]
        assert entry.prior==previous.picks and entry.mode==previous["mode"]
        assert entry.changed==(entry.prior!=entry.picks)
        assert audit(order[entry.day],entry.prior.split(),code,entry.path,entry.picks.split())==entry.eligible
    top = rows.loc["top"]
    next5 = rows.loc["next"]
    random = rows.loc[[f"r{i:03d}" for i in range(100)]]
    assert abs(top.final-worst.final)<1e-6 and abs(top.minute_dd-worst.minute_dd)<1e-8
    better = random.final>=top.final
    lower = random.minute_dd<=top.minute_dd
    return dict(pool=pool,rule=rule,excluded=code,top=top.cagr,dd=top.minute_dd,adjacent=next5.cagr,
                adjacent_dd=next5.minute_dd,previous95=random.previous.quantile(.95),
                median=random.cagr.median(),p95=random.cagr.quantile(.95),maximum=random.cagr.max(),
                better=better.sum(),both=(better&lower).sum(),lower=lower.sum(),
                positive=(random.cagr>0).sum(),before=top.before,after=top.after,
                before95=random.before.quantile(.95),after95=random.after.quantile(.95),
                edits=random.changed.sum(),paths=(random.changed>0).sum(),unchanged=(rows.changed==0).sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    risk = pd.read_csv(ROOT/"v170/results.csv",dtype={"excluded":str})
    results = pd.read_csv(OUT/"results.csv",dtype={"excluded":str})
    picks = pd.read_csv(OUT/"choices.csv",dtype={"excluded":str})
    assert len(results)==1020 and len(picks)==61200
    stats = []
    for pool in POOLS:
        check = []
        for rule in REFERENCES:
            frame = risk[(risk.pool==pool)&(risk.flat_rule==rule)]
            worst = frame.sort_values(["final","excluded"]).iloc[0]
            rows = results[(results.pool==pool)&(results.flat_rule==rule)].set_index("start")
            choices = picks[(picks.pool==pool)&(picks.flat_rule==rule)]
            stats.append(group(pool,rule,rows,choices,worst))
            check.append(choices.drop(columns="flat_rule").sort_values(["path","day"]).reset_index(drop=True))
        if check[0].excluded.iloc[0]==check[1].excluded.iloc[0]:
            pd.testing.assert_frame_equal(*check)
    summary = pd.DataFrame(stats)
    summary.to_csv(OUT/"summary.csv",index=False)
    print(summary[["pool","rule","top","p95","better","both","adjacent","edits"]].round(5).to_string(index=False))
