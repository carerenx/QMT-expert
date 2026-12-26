# 离线复核 python Stragety/Impulse/check_turnover144.py。独立重建V144与V145名单、目标、账户，见 V144.md、V145.md。
import pandas as pd
from main_data import ROOT
from pool_audit_core import verify


def reference_lists():
    ranks = pd.read_csv(ROOT/"v84/ranking.csv",dtype={"code":str})
    assert len(ranks)==2860 and ranks.code.is_unique
    order = ranks.loc[~ranks.index300].sort_values(["turnover","code"],ascending=[False,True]).code.head(14).tolist()
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str})
    primary = scores.sort_values(["combined","code"],ascending=[False,True]).code.tolist()
    return primary,order


def inspect(version):
    primary,order = reference_lists()
    out = ROOT/version
    members = pd.read_csv(out/"members.csv",dtype=str)
    pools = {k:members[k].dropna().tolist() for k in members}
    assert pools["combined"]==sorted(primary[:105])
    assert pools["turn7"]==sorted(primary[:98]+order[:7])
    if version=="v144":
        assert pools["top98"]==sorted(primary[:98]) and len(pools)==3
        pools["original"] = pd.read_csv(ROOT/"v142/members.csv",dtype=str).original.tolist()
        baselines = dict(original="v142",combined="v142")
    else:
        assert pools["next7"]==sorted(primary[:98]+order[7:14]) and len(pools)==10
        for code in order[:7]:
            assert pools["omit_"+code]==sorted(primary[:98]+[c for c in order[:8] if c!=code])
        baselines = dict(combined="v144",turn7="v144")
    events = verify(out,pools,baselines=baselines)
    t = pd.read_csv(out/"results.csv")
    changes = []
    for k,e in events.items():
        for base in baselines:
            matches = [len(set(a.split())&set(b.split())) for a,b in zip(e.picks,events[base].picks,strict=True)]
            changes.append(dict(pool=k,base=base,names=len(set(pools[k])&set(pools[base])),
                                match=sum(matches),changed=sum(n<5 for n in matches)))
    pd.DataFrame(changes).to_csv(out/"overlap.csv",index=False)
    wide = t.pivot(index=["key","flat_rule","window"],columns="pool",values="final")
    for col in ("turn7","combined"):
        change = wide.div(wide[col],axis=0)-1
        change.to_csv(out/("vs_"+col+".csv"))
        print(change.agg(["min","max"]).T)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    for version in ("v144","v145"):
        inspect(version)
