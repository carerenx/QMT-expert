# 离线复核 python Stragety/Impulse/check_replace141.py。按原观察器独立重算四组每日名单，见 V141.md。
import pandas as pd
from main_data import ROOT
from breadth_core import market
from observation_core import observe,VERSION
from validation_core import check_lock

OUT = ROOT/"v141"


def verify_targets(m,arm,names):
    expected = pd.read_csv(OUT/arm/m.pool/"targets.csv",index_col=0,dtype=str)
    days = m.days.strftime("%Y-%m-%d").tolist()
    assert days[0]>="2020-01-01" and days[-1]=="2026-08-06"
    assert len(expected)==1355 and expected.index.tolist()==[d for d in days if d>="2021"]
    amount = m.amount.to_numpy()
    state = dict(date=days[20],codes=m.codes,version=VERSION,mode="cash",targets=[],remaining=0)
    cutoff = "2024-01-01" if arm in ("prior5","late5") else "2020-01-01"
    cols = [m.codes.index(c) for c in names]
    for i in range(21,len(days)):
        d = days[i]
        prior = dict(codes=m.codes,dates=days[i-20:i],close=m.close[i-20:i],
                     reference=m.reference[i-20:i],turnover=amount[i-20:i])
        stamp = d+"T10:00:00+08:00"
        volume = m.bars[i,30,:,4].copy()
        # Eligibility mask for excluded codes only. No changes to the market object or trade volume.
        if d>=cutoff:
            volume[cols] = 0.
        quote = dict(codes=m.codes,complete=True,time=stamp,bar_times=[stamp]*len(m.codes),
                     close=m.bars[i,30,:,3],volume=volume,reference=m.reference[i])
        state = observe(m.codes,days[i-20:i+1],prior,state,quote)["state"]
        if d>="2021":
            assert state["targets"]==[c for c in expected.loc[d] if c!="cash"]


def audit():
    table = pd.concat([pd.read_csv(OUT/f,dtype={"excluded":str}) for f in ("results.csv","late.csv")])
    assert len(table)==192 and not table.duplicated(["pool","key","window","flat_rule","arm"]).any()
    assert set(table.arm)=={"full1","full5","prior5","late5"}
    for label in "ABCDEF":
        m = market(label)
        entries = table[table.pool==label]
        for arm,g in entries.groupby("arm"):
            assert len(g)==8 and g.excluded.nunique()==1
            verify_targets(m,arm,g.excluded.iloc[0].split())
            for x in g.itertuples():
                key = f"{x.flat_rule}/{x.window}/{x.pool}/{x.key}"
                original = ROOT/"v137"/key
                folder = OUT/arm/key
                if arm in ("prior5","late5"):
                    for name in ("daily","orders","fills"):
                        old = pd.read_csv(original/(name+".csv"),dtype={"code":str})
                        new = pd.read_csv(folder/(name+".csv"),dtype={"code":str})
                        pd.testing.assert_frame_equal(old[old.iloc[:,0]<"2024"],new[new.iloc[:,0]<"2024"],check_exact=True)
                ledger = pd.read_csv(folder/"daily.csv")
                assert abs(ledger.nav.iloc[-1]-x.final)<1e-6
                assert abs(ledger.nav.iloc[-1]/ledger.nav[ledger.day<"2024"].iloc[-1]-1-x.later)<1e-8
        print(label,flush=True)
    table["better"] = table.relative>1e-8
    grouped = table.groupby(["pool","arm"]).agg(dict(relative=["min","max"],changes="min",better="sum"))
    grouped.to_csv(OUT/"ranges.csv")
    print(grouped)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    audit()
