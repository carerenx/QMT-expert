# 配对检查 python Stragety/Impulse/check_first165.py。离线执行，见 V165.md。
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v165"


def reconcile():
    table = pd.read_csv(ROOT/"v163/results.csv",dtype={"start":str})
    base = table[(table.rule=="all") & (table.label!="continuous")]
    assert len(base)==300
    for x in base.itertuples():
        old = ROOT/"v163/all"/x.start/str(x.capital)/"confirmed"/x.pool/x.key
        new = OUT/x.first_event/str(x.capital)/"confirmed"/x.pool/x.key
        calendar = pd.read_csv(new/"daily.csv").day
        assert calendar.iloc[0]==x.first_event and calendar.iloc[-1]<=x.last
        for file in ("daily.csv","orders.csv","fills.csv"):
            ref = pd.read_csv(old/file,dtype={"code":str})
            ref = ref[ref.iloc[:,0].isin(calendar)].reset_index(drop=True)
            actual = pd.read_csv(new/file,dtype={"code":str})
            pd.testing.assert_frame_equal(actual,ref,check_dtype=False,rtol=0,atol=1e-7)
    return len(base)


def report():
    rows = pd.read_csv(OUT/"results.csv")
    stocks = pd.read_csv(OUT/"items.csv",dtype={"code":str})
    keys = ["pool","day","capital"]
    assert len(rows)==1200 and not rows.duplicated(keys).any()
    assert len(stocks)==6000 and not stocks.duplicated(keys+["code"]).any()
    assigned = stocks.groupby(keys)
    assert assigned.size().eq(5).all()
    order = rows.set_index(keys).sort_index()
    assert assigned.shares.apply(lambda g:(g>0).sum()).eq(order.held).all()
    assert assigned.ready.sum().eq(order.ready).all()
    assert assigned.affordable.sum().eq(order.affordable).all()
    assert (order.necessary<=order.bound+1e-5).all()
    assert set(rows.capital)=={10000,30000,50000,100000}
    assert (rows.capital>=rows["bound"]).eq(rows.affordable==5).all()
    assert (stocks.cost<=stocks.allowed+1e-5).all()
    assert stocks[stocks.cause=="budget"].sent.eq(0).all()
    result = []
    for group,g in rows.groupby(["pool","capital","mode"]):
        assert len(g)==(23 if group[2]=="dip" else 37)
        result.append(dict(pool=group[0],capital=group[1],mode=group[2],events=len(g),
                           necessary=(g.capital>=g.necessary).sum(),affordable=(g.affordable==5).sum(),
                           ready=(g.ready==5).sum(),filled=(g.held==5).sum(),none=(g.held==0).sum(),
                           names=g.held.mean(),initial=g.initial.mean(),ever=(g.ever==5).sum(),
                           complete=g.complete.sum(),empty=g["empty"].sum(),lost=g.lost.sum(),
                           target=g.target_days.sum(),worst_dd=g.minute_dd.max(),
                           bound_median=g["bound"].median(),bound_max=g["bound"].max()))
    summary = pd.DataFrame(result)
    summary.to_csv(OUT/"summary.csv",index=False)
    cause = stocks.groupby(["pool","capital","mode","cause"]).size().unstack(fill_value=0)
    cause.to_csv(OUT/"causes.csv")
    return summary


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    print("first rounds verified",reconcile())
    table = report()
    print(table[table.pool=="original"].round(4).to_string(index=False))
