# 离线结果复核 python Stragety/Impulse/check_budget156.py。核对逐轮预算恢复后的局部和期末影响，见 V156.md。
import numpy as np
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v156"
BASE = ROOT/"v154"


def ledger(folder,name,key):
    return pd.read_csv(folder/"strict/10"/name/key/"daily.csv",index_col="day")


def check():
    rows = pd.read_csv(OUT/"results.csv")
    assert len(rows)==144 and not rows.duplicated(["pool","key"]).any()
    prior = pd.read_csv(BASE/"results.csv").set_index(["pool","key"])
    assert prior.index.is_unique and len(prior)==36
    output = []
    for (pool,key),g in rows.groupby(["universe","key"]):
        full = ledger(BASE,pool,key)
        half = ledger(BASE,pool+"_half",key)
        dates = pd.read_csv(BASE/(pool+"_decisions.csv"))
        assert full.index.equals(half.index) and len(full)==1355
        restore = g[g.action=="restore"].set_index("event")
        assert restore.index.tolist()==dates.day.tolist() and len(restore)==23
        assert restore.complete.sum()==22
        assert np.allclose(g.base_dd,prior.loc[(pool,key),"minute_dd"],rtol=0,atol=1e-10)
        assert np.allclose(g.half_dd,prior.loc[(pool+"_half",key),"minute_dd"],rtol=0,atol=1e-10)
        for item in g.itertuples():
            df = ledger(OUT,item.pool,key)
            assert df.index.equals(full.index) and df.targets.equals(full.targets)
            k = df.index.get_loc(item.event)
            assert item.days_changed==min(12,len(df)-k)
            control = half if item.action=="restore" else full
            delta = df.nav/control.nav
            assert np.max(abs(delta.iloc[:k]-1))<1e-9
            lower = control if item.action=="restore" else df
            higher = df if item.action=="restore" else control
            relative = lower.nav/higher.nav-1
            assert abs(relative.iloc[-1]-item.end_effect)<1e-9
            assert abs(df.nav.iloc[-1]-item.final)<1e-5
            assert abs(df.nav.loc[:"2025-12-31"].iloc[-1]-item.until_2025)<1e-5
            if item.complete:
                assert abs(relative.iloc[k+12]-item.day13)<1e-9
            else:
                assert pd.isna(item.day13) and item.event=="2026-07-29"
        only = g[g.action=="only"]
        assert only.event.tolist()==["2026-07-09"]
        worst = restore.minute_dd.idxmax()
        focus = restore.loc["2026-07-09"]
        output.append(dict(pool=pool,key=key,full=focus.base_dd,half=focus.half_dd,
                           worst=worst,worst_dd=restore.minute_dd.max(),
                           worst_complete=restore.loc[restore.complete,"minute_dd"].max(),
                           remaining=restore.dd_left.min(),keep=int((restore.dd_left>1e-9).sum()),
                           july=focus.minute_dd,only=only.minute_dd.iloc[0],
                           full_until25=focus.base_pre_dd,half_until25=focus.half_pre_dd,
                           worst_until25=restore.loc[:"2025-12-31","dd_2025"].max(),
                           lowest_equity=restore.final.min(),highest_equity=restore.final.max(),
                           full_final=focus.base_final,half_final=focus.half_final,
                           day13_better=int((restore.day13>0).sum()),
                           final_better=int((restore.end_effect>0).sum())))
    assert len(output)==6
    pd.DataFrame(output).to_csv(OUT/"comparison.csv",index=False)
    group = rows[(rows.action=="restore")&rows.complete].groupby("event")
    summary = group.agg(n=("pool","size"),day13_min=("day13","min"),day13_median=("day13","median"),
                        day13_max=("day13","max"),day13_better=("day13",lambda v:int((v>0).sum())),
                        end_effect=("end_effect","median"),end_better=("end_effect",lambda v:int((v>0).sum())))
    assert len(summary)==22 and summary.n.eq(6).all()
    summary.to_csv(OUT/"events.csv")
    print("verified",len(rows),"paths",len(summary),"complete rounds")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()
