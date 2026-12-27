# 离线核验 python Stragety/Impulse/check_updates231.py。无交易入口，见V231.md。
# 全日期验证T−1补查无重复、两池共有股保留、触发时目标含于范围，统计补查的实际工作量。
import pandas as pd
from change_limit_core import names,reference
from formation_window_core import LAST
from main_data import ROOT

OUT = ROOT/"v231"


def audit():
    groups = names()
    results = []
    for pool,codes in groups.items():
        path = reference(pool,"strict") if pool in ("blend","turnover") else ROOT/"v193"/pool/"strict"
        log = pd.read_csv(path/"minutes.csv",keep_default_na=False,index_col="day")
        daily = pd.read_csv(OUT/pool/"daily.csv",keep_default_na=False,dtype=str)
        assert not daily.duplicated(["pair","day"]).any()
        for row in daily.to_dict("records"):
            day = row["day"]
            i = log.index.get_loc(day)
            assert log.index[i-1]==row["previous"] and row["stamp"]<row["previous"]
            if i>=11:
                assert log.index[i-11]==row["stamp"]
            other = groups[row["other"]]
            unique = codes-other
            shared = codes&other
            base = set(row["base"].split())
            added = set(row["last"].split())
            assert len(base)==(len(unique)+2)//3 and not base&added
            assert len(added)==len(row["last"].split()) and base|added<=unique
            assert added<=set(row["daily"].split())
            stage = "later" if day>LAST else "common"
            assert row["stage"]==stage
            trigger = (log.at[day,"mode"],log.at[day,"left"]) in (("dip",11),("jump",2))
            target = set(log.at[day,"picks"].split()) if trigger else set()
            assert target<=base|added|shared
            hits = target&added
            assert hits==target-base-shared
            results.append(dict(stage=stage,pair=row["pair"],pool=pool,day=day,trigger=trigger,
                                n=len(target&unique),added=len(added),used=len(hits),
                                active=len(added) if trigger else 0,changed=int(bool(added))))
    return pd.DataFrame(results)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    items = audit()
    by = ["stage","pair","pool"]
    totals = items.groupby(by)[["n","trigger","added","changed","active","used"]].sum()
    check = pd.read_csv(OUT/"summary.csv")
    for method,key in (("last","sum"),("start","missed")):
        ref = check[check.method==method].set_index(by)
        assert totals.n.equals(ref.n) and totals.trigger.equals(ref.sessions)
        assert totals["added" if method=="last" else "used"].equals(ref[key])
    totals.to_csv(OUT/"work.csv")
    print(totals.groupby(level=0).sum())
