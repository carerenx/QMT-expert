# 离线复核 python Stragety/Impulse/check_pairs146.py。独立核验双股退出、递补和逐笔账户，见 V146.md。
from itertools import combinations
import pandas as pd
from main_data import ROOT
from check_turnover144 import reference_lists
from pool_audit_core import verify

OUT = ROOT/"v146"


def pair_lists(frame,primary,order):
    assert frame.shape==(105,23)
    assert sorted(frame.combined)==sorted(primary[:105])
    assert sorted(frame.turn7)==sorted(primary[:98]+order[:7])
    pools = {k:frame[k].tolist() for k in frame}
    for a,b in combinations(order[:7],2):
        k = "remove_"+a+"_"+b
        assert sorted(pools[k])==sorted(primary[:98]+[c for c in order[:9] if c not in (a,b)])
    return pools


def donor_lists(frame,primary,order):
    assert frame.shape==(105,46)
    pools = {k:frame[k].dropna().tolist() for k in frame}
    assert pools["combined"]==sorted(primary[:105])
    assert pools["turn7"]==sorted(primary[:98]+order[:7])
    for missing in ("002466","600536"):
        remaining = [c for c in primary[:98]+order[:7] if c not in (missing,"002400")]
        key = "out_"+missing+"_"
        assert len(remaining)==103 and sorted(remaining)==pools[key+"none"]
        for a,b in combinations(order[7:14],2):
            assert pools[key+a+"_"+b]==sorted(remaining+[a,b])
    return pools


def donors(primary,order):
    out = OUT/"donors"
    frame = pd.read_csv(out/"members.csv",dtype=str)
    pools = donor_lists(frame,primary,order)
    verify(out,pools,baselines=dict(combined="v146",turn7="v146"),primary_only=True)
    results = pd.read_csv(out/"results.csv")
    for code in ("002466","600536"):
        prev = OUT/"strict/10"/("remove_"+code+"_002400")/"1_long"
        check = out/"strict/10"/("out_"+code+"_002074_000636")/"1_long"
        for name in ("daily.csv","orders.csv","fills.csv"):
            pd.testing.assert_frame_equal(pd.read_csv(prev/name),pd.read_csv(check/name),
                                          check_exact=False,rtol=0,atol=1e-7)
        selected = results[results.pool.str.contains(code)&~results.pool.str.endswith("none")]
        assert len(selected)==21
        print(code,int(selected.relative.lt(0).sum()),selected.relative.median())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    primary,order = reference_lists()
    frame = pd.read_csv(OUT/"members.csv",dtype=str)
    pools = pair_lists(frame,primary,order)
    verify(OUT,pools,baselines=dict(combined="v145",turn7="v145"))
    table = pd.read_csv(OUT/"results.csv")
    wide = table.pivot(index=["key","flat_rule","window"],columns="pool",values="final")
    pairs = wide.drop(columns=["combined","turn7"])
    for base in ("combined","turn7"):
        gaps = pairs.div(wide[base],axis=0)-1
        gaps.to_csv(OUT/("vs_"+base+".csv"))
        print(base,int((gaps<0).sum().sum()),int((gaps<0).all().sum()),int((gaps>0).all().sum()))
        print(gaps.loc[("1_long","strict",10)].sort_values().head())
    donors(primary,order)
