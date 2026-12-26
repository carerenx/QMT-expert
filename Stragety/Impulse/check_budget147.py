# 离线复核 python Stragety/Impulse/check_budget147.py。检查V147预算、逐笔账户及首两日敏感性，见 V147.md。
import pandas as pd
from main_data import ROOT
from pool_audit_core import verify
from check_pool142 import labels
from delayed_core import run
from rematch_core import Router
from exit_core import separate
from shortage_core import Shortage
from selection_core import assemble_pool,market_cache

OUT = ROOT/"v147"


def limits_for(k):
    plans = pd.read_csv(OUT/(k+"_targets.csv"),dtype=str,index_col=0)
    signals = pd.read_csv(OUT/(k+"_signals.csv"))
    mapping = labels(plans,signals)
    return {pd.Timestamp(d):.5 if v["mode"]=="dip" else 1. for d,v in mapping.items()}


def carry(codes,table):
    dest = OUT/"carry"
    dest.mkdir(exist_ok=True)
    cache,days = market_cache(codes,dest)
    saved = pd.read_csv(ROOT/"v64/data/audit.csv",dtype={"code":str})
    historical = saved[saved.accepted & saved.code.ne("510300")].code.tolist()
    assert sorted(historical)==codes and historical!=codes
    prior = pd.read_csv(ROOT/"v81/A/base/targets.csv",index_col=0,parse_dates=True,dtype=str)
    fresh = pd.read_csv(OUT/"original_targets.csv",index_col=0,parse_dates=True,dtype=str)
    assert prior.iloc[2:].equals(fresh.iloc[2:]) and fresh.iloc[:2].eq("cash").all().all()
    assert prior.iloc[:2].ne("cash").all().all()
    limits = limits_for("original")
    rows = []
    subset = table[(table.base=="original")&(table.arm!="full")]
    assert len(subset)==16
    for sort,universe in (("original",historical),("sorted",codes)):
        m = assemble_pool("original",universe,cache,days)
        for x in subset.itertuples():
            record = dict(key=x.key,arm=x.arm,rule=x.flat_rule,window=x.window,sort=sort)
            for label,plans in (("carry",prior),("fresh",fresh)):
                if sort=="sorted" and label=="fresh":
                    record[label] = x.final
                    continue
                route = Router(x.window,early=True)
                m.pool = x.pool
                folder = dest/sort/label/x.flat_rule/str(x.window)
                allocator = Shortage(m.codes,plans) if x.arm=="lots" else None
                result = run(m,x.stress,"long",plans,folder,separate,lambda names:not names,
                             flat_rule=x.flat_rule,router=route,limits=limits,shortage=allocator)
                assert not route.audit
                path = folder/x.pool/x.key
                trades = pd.DataFrame(route.trades,columns="date code start minute qty price fee detail".split())
                trades.to_csv(path/"fills.csv",index=False)
                if label=="carry" and sort=="original":
                    old = "v140/lots" if x.arm=="lots" else "v139/half"
                    source = ROOT/old/x.flat_rule/str(x.window)/"A"/x.key
                    for name in ("daily.csv","orders.csv","fills.csv"):
                        pd.testing.assert_frame_equal(pd.read_csv(source/name),pd.read_csv(path/name),
                                                      check_exact=False,atol=1e-7,rtol=0)
                record[label] = result["final"]
            rows.append(record)
        del m
    pd.DataFrame(rows).to_csv(dest/"comparison.csv",index=False)
    report = compare_starts(pd.DataFrame(rows))
    report.to_csv(dest/"allocation_effect.csv")
    print(report.agg(["min","max"]))


def compare_starts(data):
    assert len(data)==32
    ratios = {}
    for start in ("carry","fresh"):
        equity = data.pivot(index=["key","rule","window"],columns=["arm","sort"],values=start)
        assert equity.shape==(8,4) and equity.notna().all().all()
        first = equity.xs("original",level=1,axis=1)
        second = equity.xs("sorted",level=1,axis=1)
        pd.testing.assert_frame_equal(first,second,check_exact=False,rtol=0,atol=1e-7)
        ratios[start] = first.lots/first.half-1
    return pd.DataFrame(ratios)


def audit():
    versions = dict(turn7="v144",original="v142",combined="v144",next7="v145",
                    remove_002466_002400="v146",remove_600536_002400="v146")
    members = pd.read_csv(OUT/"members.csv",dtype=str)
    pools = {}
    for k,v in versions.items():
        codes = pd.read_csv(ROOT/v/"members.csv",dtype=str)[k].tolist()
        assert members[k].tolist()==codes
        for suffix in ("","_half","_lots"):
            pools[k+suffix] = codes
    verify(OUT,pools,baselines=versions)
    table = pd.read_csv(OUT/"results.csv")
    caps = {k:limits_for(k) for k in versions}
    counts = []
    for x in table.itertuples():
        p = OUT/x.flat_rule/str(x.window)
        path = p/x.pool/x.key
        daily = pd.read_csv(path/"daily.csv",index_col="day")
        assert daily.missing.sum()==x.lost and daily.missing.gt(0).sum()==x.miss
        counts.append(dict(pool=x.pool,arm=x.arm,key=x.key,window=x.window,flat_rule=x.flat_rule,
                           zero=daily.missing.eq(5).sum(),one=daily.missing.eq(4).sum()))
        if x.arm!="lots":
            continue
        costs = pd.read_csv(path/"budget.csv",dtype={"code":str})
        assert costs.day.nunique()==x.shortages and not costs.duplicated(["day","code"]).any()
        for day,group in costs.groupby("day"):
            assert caps[x.base][pd.Timestamp(day)]==.5
            assert group.required.sum()>group.slot.sum() and group.assigned.sum()<=group.slot.sum()+1e-6
            assert (group.assigned.eq(0)|(group.assigned+1e-6>=group.required)).all()
        half = pd.read_csv(p/(x.base+"_half")/x.key/"daily.csv",index_col="day")
        start = min(costs.day,default="9999")
        pd.testing.assert_frame_equal(half[half.index<start],daily[daily.index<start],check_exact=True)
    pd.DataFrame(counts).to_csv(OUT/"sparse.csv",index=False)
    carry(members.original.tolist(),table)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    audit()
