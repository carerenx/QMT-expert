# 离线时间检验：python Stragety/Impulse/timecheck81.py。无实盘。见 V73.md。
# 固定V81为前9日至10点跌4%高波动5只持12天，前2日涨2.5%滞后动量5只持3天。
# 另按每年末A至D表现重选180组，仅作时间稳定性诊断。2020年4至9月仅作补充检验。
from itertools import product
import numpy as np
import pandas as pd
from breadth_core import STUDY, market, MarketSignals, baskets, horizon, read, replay
from horizon_core import build
from validation_core import verify, check_lock

DEST = STUDY.parent/"v81"
FOLDER = DEST/"time"


def history():
    rows = []
    for pool in "ABCD":
        m = market(pool)
        f = MarketSignals(m)
        groups = baskets(f)
        frame = read(f)
        for params in product((3,4,5),(6,8,10,12,15),(1.5,2,2.5),(2,3,4,5)):
            key = "_".join(map(str,params))
            plan = horizon(frame,groups,*params)
            for year in range(2022,2027):
                result = replay(m,plan,until=year)
                rows.append(dict(pool=pool,key=key,year=year,cagr=result["cagr"]))
        del f
        del m
        print(pool,"fit",flush=True)
    grid = pd.DataFrame(rows)
    grid.to_csv(FOLDER/"rolling_grid.csv",index=False)
    keys = {}
    for year,frame in grid.groupby("year"):
        weakest = frame.groupby("key").cagr.min()
        keys[year] = weakest.idxmax()
    pd.Series(keys).to_csv(FOLDER/"keys.csv",index_label="effective_year",header=["key"])
    return keys


def diagnostics(keys):
    rows = []
    for pool in "EFABCD":
        m = market(pool)
        f = MarketSignals(m)
        fixed = build(f)
        rolling = np.full_like(fixed,-1)
        for year,key in keys.items():
            idx = m.days.year==year
            rolling[idx] = build(f,key)[idx]
        for name,plan,options in [
            ("rolling",rolling,dict(year="2022")),
            ("fixed",fixed,dict(year="2022")),
            ("2020",fixed,dict(year="2020-04-01",until="2020-10-01")),
            ("extra5bp",fixed,dict(year="2021",capital=100000.,extra=.0005))]:
            out = FOLDER/pool/name
            result = replay(m,plan,save=out,**options)
            verify(m,out,plan,**options)
            if name=="2020":
                result["cagr"] = np.nan
            rows.append(dict(pool=pool,name=name,ret=result["final"]/100000-1,**result))
        del f
        del m
    frame = pd.DataFrame(rows)
    frame.to_csv(FOLDER/"diagnostics.csv",index=False)
    print(frame[["pool","name","ret","cagr","dd"]].round(4).to_string(index=False))


if __name__=="__main__":
    assert check_lock(DEST/"verified.json")["key"]=="4_12_2.5_3"
    FOLDER.mkdir(exist_ok=True)
    keys = history()
    print(keys,flush=True)
    diagnostics(keys)
