# 离线复核 python Stragety/Impulse/check_boundary143.py。重建交换名单、每轮入选和成交账本，见 V143.md。
import pandas as pd
from main_data import ROOT
from pool_audit_core import verify

OUT = ROOT/"v143"


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str})
    members = pd.read_csv(OUT/"members.csv",dtype=str)
    pools = {k:set(members[k].dropna()) for k in members}
    a = pools["original"]
    b = pools["combined"]
    outside = set("000630 000960 002074 002466 002709 600392 600536".split())
    assert a-set(scores.code)==outside
    donors = set(scores[scores.code.isin(b-a)].sort_values(["combined","code"],ascending=[False,True]).tail(7).code)
    assert pools["minus"]==a-outside and pools["plus"]==b|outside
    assert pools["old_swap"]==(a-outside)|donors and pools["new_swap"]==(b-donors)|outside
    pools["old_restore"] = pools["old_swap"]
    pools["new_restore"] = pools["new_swap"]
    overrides = {("old_restore","2021-02-10"):a,("new_restore","2021-02-10"):b}
    events = verify(OUT,pools,overrides,dict(original="v142",combined="v142"))
    t = pd.read_csv(OUT/"results.csv")
    for x in t.itertuples():
        pairs = zip(events[x.pool].picks,events[x.base].picks,strict=True)
        counts = [len(set(p.split())&set(q.split())) for p,q in pairs]
        assert sum(n<5 for n in counts)==x.changes and sum(counts)==x.same
    print(t.groupby("pool").relative.agg(["min","max"]))
