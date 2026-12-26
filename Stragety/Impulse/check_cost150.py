# 离线复核 python Stragety/Impulse/check_cost150.py。检查V150的预算、实际持股与同窗基准，见 V150.md。
from itertools import product
import pandas as pd
from main_data import ROOT
from restart_audit_core import audit_case
from selection_core import market_cache,assemble_pool

OUT = ROOT/"v150"


def budget_check(folder,x,signals):
    costs = pd.read_csv(folder/"budget.csv",dtype={"code":str})
    assert costs.day.nunique()==x.shortages and not costs.duplicated(["day","code"]).any()
    targets = signals.set_index("day")
    for day,b in costs.groupby("day"):
        event = targets.loc[:day].iloc[-1]
        assert event["mode"]=="dip"
        picks = event.picks.split()
        assert len(b)+b.held.iloc[0]==5
        assert b.slot.nunique()==1 and b.required.sum()>b.slot.sum()
        assert (b.assigned>=0).all() and b.assigned.sum()<=b.slot.sum()+1e-6
        ordered = b.assign(rank=b.code.map(picks.index)).sort_values(["required","rank"])
        chosen = ordered.required.cumsum()<=b.slot.sum()+1e-8
        assert chosen.equals(ordered.assigned.gt(0))
        assert (ordered.loc[chosen,"assigned"]+1e-6>=ordered.loc[chosen,"required"]).all()
    return min(costs.day,default="9999")


def inspect():
    table = pd.read_csv(OUT/"results.csv")
    assert len(table)==360 and table.method.eq("cost").all() and table.arm.eq("lots").all()
    pools = pd.read_csv(OUT/"members.csv",dtype=str)
    assert pools.equals(pd.read_csv(ROOT/"v148/members.csv",dtype=str))
    quarters = [y*100+k for y in range(2021,2026) for k in (1,4,7,10) if (y,k)<=(2025,7)]
    grid = set(product(pools,quarters+[20250807],[10000,29700,30000,30300,50000,100000]))
    assert set(zip(table.pool,table.start,table.capital))==grid
    previous = pd.read_csv(OUT/"audit.csv")
    cache,days = market_cache(set(pools.values.flatten()),OUT)
    assert previous.equals(pd.read_csv(OUT/"audit.csv"))
    ranks = {}
    for version in ("v148","v149"):
        for section in ("","latest"):
            data = pd.read_csv(ROOT/version/section/"results.csv")
            for x in data[data.arm=="lots"].itertuples():
                ranks[x.pool,x.start,x.capital] = (ROOT/version/section,x)
    checks = []
    for k in pools:
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        signals = pd.read_csv(ROOT/"v147"/(k+"_signals.csv"))
        for x in table[table.pool==k].itertuples():
            source,base = ranks[k,x.start,x.capital]
            assert x.stress and x.first_event==base.first_event and x.key==base.key
            path = str(x.start)+"/"+str(x.capital)+"/lots/"+k+"/"+x.key
            dest = OUT/path
            low,events = audit_case(m,OUT,x,signals,compare=False)
            first = budget_check(dest,x,signals)
            for file,field in [("daily","day"),("fills","date"),("orders","date")]:
                before = pd.read_csv(source/path/(file+".csv"),dtype={"code":str})
                after = pd.read_csv(dest/(file+".csv"),dtype={"code":str})
                pd.testing.assert_frame_equal(before[before[field]<first],after[after[field]<first],
                                              check_exact=False,rtol=0,atol=1e-7)
            checks.append(dict(pool=k,start=x.start,capital=x.capital,first_short=first,low=low,
                               rank=base.gain,cost=x.gain,gap=x.gain-base.gain,risk=x.dd-base.dd,
                               lost=x.lost-base.lost,empty=x.empty-base.empty,fees=x.fees-base.fees))
        print(k,len(checks),flush=True)
        del m
    report = pd.DataFrame(checks)
    report.to_csv(OUT/"checks.csv",index=False)
    near = report[report.capital.between(29700,30300)]
    changes = {}
    for method in ("rank","cost"):
        gains = near.pivot(index=["pool","start"],columns="capital",values=method)
        changes[method] = gains[[29700,30300]].sub(gains[30000],axis=0).abs().max(axis=1)
    pd.DataFrame(changes).to_csv(OUT/"sensitivity.csv")
    print(len(table),report.low.min(),table.attempts.sum(),table.executions.sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    inspect()
