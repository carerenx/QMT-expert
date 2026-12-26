# 离线结果复核 python Stragety/Impulse/check_influence155.py。核对逐次退出前的申报、分笔与日账，见 V155.md。
import numpy as np
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v155"
PRIOR = ROOT/"v154"


def verify():
    rows = pd.read_csv(OUT/"results.csv")
    assert len(rows)==144 and not rows.duplicated(["pool","key"]).any()
    prior = pd.read_csv(PRIOR/"results.csv").set_index(["pool","key"])
    assert len(prior)==36 and prior.index.is_unique
    rows["day12"] = np.nan
    rows["next_targets"] = -1
    summaries = []
    for universe in ("original","combined","turn7"):
        events = pd.read_csv(PRIOR/(universe+"_decisions.csv"))
        earlier = events[events.early].set_index("day")
        assert len(earlier)==11 and earlier.complete.all()
        for budget in ("full","half"):
            name = universe if budget=="full" else universe+"_half"
            for key in ("1_long","0_long"):
                sample = rows[(rows.universe==universe)&(rows.budget==budget)&(rows.key==key)]
                undo = sample[sample.action=="undo"].set_index("event")
                only = sample[sample.action=="only"]
                assert undo.index.equals(earlier.index) and only.event.tolist()==["2026-07-09"]
                for item in sample.itertuples():
                    control = name if item.action=="only" else name+"_conditional"
                    end = earlier.loc[item.event,"check"]
                    assert item.exit_day==earlier.loc[item.event,"first_exit"]
                    assert item.comparison_end>earlier.loc[item.event,"end"]
                    for f in ("orders","fills","daily"):
                        left = pd.read_csv(PRIOR/"strict/10"/control/key/(f+".csv"),dtype={"code":str})
                        right = pd.read_csv(OUT/"strict/10"/item.pool/key/(f+".csv"),dtype={"code":str})
                        col = "day" if f=="daily" else "date"
                        pd.testing.assert_frame_equal(left[left[col]<=end],right[right[col]<=end],
                                                      check_dtype=False,rtol=0,atol=1e-7)
                    shorter = left if item.action=="undo" else right
                    longer = right if item.action=="undo" else left
                    assert shorter.day.equals(longer.day)
                    assert len(shorter)==1355 and shorter.day.iloc[-1]=="2026-08-06"
                    ratio = shorter.set_index("day").nav/longer.set_index("day").nav
                    cutoff = earlier.loc[item.event,"end"]
                    rows.loc[item.Index,"day12"] = ratio.loc[cutoff]-1
                    rows.loc[item.Index,"next_targets"] = longer.set_index("day").loc[item.comparison_end,"targets"]
                    assert ratio.index[ratio.index.get_loc(cutoff)+1]==item.comparison_end
                    assert abs(item.base_dd-prior.loc[(name,key),"minute_dd"])<1e-9
                    assert abs(item.conditional_dd-prior.loc[(name+"_conditional",key),"minute_dd"])<1e-9
                    assert abs(ratio.loc[item.comparison_end]-1-item.local)<1e-10
                    assert abs(ratio.iloc[-1]-1-item.overall)<1e-10
                    assert abs(shorter.nav.iloc[-1]-(item.conditional_final if item.action=="undo" else item.final))<1e-6
                    assert abs(longer.nav.iloc[-1]-(item.final if item.action=="undo" else item.base_final))<1e-6
                    assert np.isclose(shorter.set_index("day").loc[item.exit_day,"targets"],0)
                    assert longer.set_index("day").loc[item.exit_day,"targets"]==5
                focus = undo.iloc[-1]
                effects = undo.minute_dd-undo.conditional_dd
                summaries.append(dict(pool=name,key=key,base=focus.base_dd,conditional=focus.conditional_dd,
                                      undo=focus.minute_dd,only=only.minute_dd.iloc[0],
                                      retained=focus.base_dd-focus.minute_dd,
                                      local_wins=int((undo.local>0).sum()),final_wins=int((undo.overall>0).sum()),
                                      strongest=effects.idxmax(),july_local=focus.local,july_end=focus.overall,
                                      undo_final=focus.final/focus.base_final-1,only_final=only.overall.iloc[0]))
    pd.DataFrame(summaries).to_csv(OUT/"comparison.csv",index=False)
    assert rows.day12.notna().all() and rows.next_targets.isin([0,5]).all()
    g = rows[rows.action=="undo"].groupby("event")
    data = g.agg(n=("pool","size"),local_wins=("local",lambda x:int((x>0).sum())),
                 local_min=("local","min"),local_max=("local","max"),local_median=("local","median"),
                 final_wins=("overall",lambda x:int((x>0).sum())),final_median=("overall","median"))
    assert len(data)==11 and data.n.eq(12).all()
    data["wins_day12"] = g.day12.apply(lambda x:int((x>0).sum()))
    data["with_targets_day13"] = g.next_targets.apply(lambda x:int((x>0).sum()))
    data.to_csv(OUT/"events.csv")
    print("passed",len(rows),"paths",len(data),"events")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    verify()
