# 离线复核 python Stragety/Impulse/check_single232.py。须先运行V232及V196，无实盘，见V232.md。
# 对照所有可排日的名单规模与前夜工作量，以及原十点从首名至第五只合格股的完整检查顺序。
import pandas as pd
from capital_core import POOLS
from main_data import ROOT

OUT = ROOT/"v232"


def audit(pool):
    table = pd.read_csv(OUT/(pool+".csv"),dtype=str)
    events = pd.read_csv(OUT/"events.csv",dtype=str,keep_default_na=False)
    events = events[events.pool==pool].set_index(["day","method"])
    codes = set(pd.read_csv(ROOT/"v157/members.csv",dtype=str)[pool].dropna())
    full = pd.read_csv(ROOT/"v196/prefix.csv",dtype={"code":str})
    prefix = {k:g for k,g in full[(full.pool==pool)&(full.day>"2021-01-06")].groupby("day")}
    assert len(prefix)==59
    rows = []
    for day,g in table.groupby("day",sort=False):
        assert g.stage.nunique()==1 and g.stamp.nunique()==g.previous.nunique()==1
        assert g.stamp.iloc[0]<g.previous.iloc[0]<day
        lists = {t.method:t.watch.split() for t in g.itertuples()}
        for t in g.itertuples():
            assert len(set(lists[t.method]))==int(t.size)==len(lists[t.method])
            assert set(lists[t.method])<=codes
        start = lists["start"]
        k = len(start)
        assert len(lists["update"])==len(lists["equal"])
        assert lists["update"][:k]==start and lists["equal"][:k]==lists["late"]
        assert k==(len(codes)+2)//3
        trace = prefix.pop(day,None)
        for method,order in lists.items():
            delta = set(order)-set(start)
            if method=="update":
                assert len(delta)==len(order)-k
            missing = []
            n = 0
            absent = []
            if trace is not None:
                event = events.loc[(day,method)]
                selected = trace[trace.status=="eligible"].code.tolist()
                assert selected==event.target.split() and len(selected)==5
                missing = [c for c in selected if c not in order]
                assert missing==event.missed.split()
                n = len(trace)
                absent = [c for c in trace.code if c not in order]
            rows.append(dict(pool=pool,stage=g.stage.iloc[0],day=day,method=method,add=len(delta),drop=len(set(start)-set(order)),
                             seats=len(missing),triggers=int(trace is not None),checked=n,unseen=len(absent),
                             incomplete=int(bool(absent)),missing=" ".join(missing),outside=" ".join(absent)))
    assert not prefix
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    data = pd.DataFrame([r for pool in POOLS for r in audit(pool)])
    assert len(data)==1345*5*4 and not data.duplicated(["pool","method","day"]).any()
    by = ["pool","stage","method"]
    summary = data.groupby(by).agg(days=("add","size"),mean_new=("add","mean"),max_new=("add","max"),
                                    mean_dropped=("drop","mean"),triggers=("triggers","sum"),missed=("seats","sum"),
                                    prefix_count=("checked","sum"),not_checked=("unseen","sum"),incomplete=("incomplete","sum"))
    base = pd.read_csv(OUT/"summary.csv").set_index(by)
    assert (summary.missed==5*base.sessions-base.hit).all()
    assert summary.triggers.equals(base.sessions) and summary.days.equals(base.days)
    summary.to_csv(OUT/"work.csv")
    data.to_csv(OUT/"check.csv",index=False)
    print(summary.groupby("method")[["missed","prefix_count","not_checked","incomplete"]].sum().to_string())
    print(summary.xs("equal",level=2)[["mean_new","max_new","incomplete"]].round(3).to_string())
