# 离线复核 python Stragety/Impulse/check_restarts148.py。逐笔重建V148账本及完整轮次，见 V148.md。
from itertools import product
import pandas as pd
from main_data import ROOT
from selection_core import market_cache,assemble_pool
from restart_audit_core import audit_case

OUT = ROOT/"v148"


def check():
    table = pd.read_csv(OUT/"results.csv")
    expected = pd.read_csv(ROOT/"v147/members.csv",dtype=str)
    pools = pd.read_csv(OUT/"members.csv",dtype=str)
    assert pools.equals(expected[["turn7","original","combined"]])
    quarters = [y*100+k for y in range(2021,2026) for k in (1,4,7,10) if (y,k)<=(2025,7)]
    grid = set(product(pools.columns,quarters,[10000,30000,50000,100000],["full","half","lots"]))
    assert len(table)==len(grid)==684 and set(zip(table.pool,table.start,table.capital,table.arm))==grid
    assert table.stress.all() and table.key.eq("1_long").all()
    old = pd.read_csv(OUT/"audit.csv")
    cache,days = market_cache(set(pools.values.flatten()),OUT)
    assert old.equals(pd.read_csv(OUT/"audit.csv"))
    extra = OUT/"latest"
    latest = pd.read_csv(extra/"results.csv")
    assert len(latest)==36 and latest.start.eq(20250807).all()
    assert set(zip(latest.pool,latest.capital,latest.arm))=={(k,c,a) for k,q,c,a in grid}
    assert pd.read_csv(extra/"members.csv",dtype=str).equals(pools)
    assert pd.read_csv(extra/"audit.csv").equals(old)
    additions = []
    checks = []
    spans = []
    for k in pools:
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        signals = pd.read_csv(ROOT/"v147"/(k+"_signals.csv"))
        for x in table[table.pool==k].itertuples():
            low,events = audit_case(m,OUT,x,signals)
            label = dict(pool=k,start=x.start,capital=x.capital,arm=x.arm)
            checks.append(dict(low=low,**label))
            spans.extend(dict(**label,**event) for event in events)
        for x in latest[latest.pool==k].itertuples():
            low,events = audit_case(m,extra,x,signals,compare=False)
            assert x.first=="2025-08-07" and x.last=="2026-08-06" and x.first_event=="2025-08-25"
            folder = str(x.capital)+"/"+x.arm+"/"+k+"/"+x.key
            early = OUT/"202507"/folder
            late = extra/str(x.start)/folder
            for name,field in (("daily.csv","day"),("orders.csv","date"),("fills.csv","date")):
                before = pd.read_csv(early/name,dtype={"code":str})
                after = pd.read_csv(late/name,dtype={"code":str})
                left = before[before[field]>=x.first].reset_index(drop=True)
                right = after[after[field]<="2026-06-30"].reset_index(drop=True)
                pd.testing.assert_frame_equal(left,right,check_exact=False,rtol=0,atol=1e-7)
            old_nav = pd.read_csv(early/"daily.csv").nav.iloc[-1]
            additions.append(dict(pool=k,capital=x.capital,arm=x.arm,low=low,through_june=old_nav/x.capital-1,
                                  through_august=x.gain,extra_return=x.final/old_nav-1))
        print(k,len(checks),flush=True)
        del m
    pd.DataFrame(additions).to_csv(extra/"increment.csv",index=False)
    report = pd.DataFrame(checks)
    report.to_csv(OUT/"checks.csv",index=False)
    pd.DataFrame(spans).to_csv(OUT/"events.csv",index=False)
    print(len(report),report.low.min(),table.attempts.sum(),table.executions.sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()
