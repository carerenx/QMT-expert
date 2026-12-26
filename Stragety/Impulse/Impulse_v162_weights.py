# 离线检查 python Stragety/Impulse/Impulse_v162_weights.py。需V157、V161结果，无实盘入口，见V162.md。
# 沿用三日反弹确认全部成交，逐分钟追溯每段持股首次超30%及峰值，不改变选股或下单。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from main_data import ROOT,times
from selection_core import calendar,market_cache
from weight_core import trace
from validation_core import check_lock

OUT = ROOT/"v162"
BASE = ROOT/"v157"
SHORT = ROOT/"v161"
POOLS = ["original","combined","turn7","E","F"]


def sources(pool):
    rows = pd.read_csv(SHORT/"results.csv",dtype={"start":str})
    for x in rows[(rows.pool==pool)&(rows.arm=="confirmed")].itertuples():
        label = "latest" if x.latest else "quarter"
        folder = SHORT/"latest" if x.latest else SHORT
        path = folder/x.start/str(x.capital)/x.arm/pool/x.key
        yield label,x,path,SHORT/pool/(x.start+"_targets.csv")
    rows = pd.read_csv(BASE/"results.csv")
    for x in rows[(rows.universe==pool)&(rows.rule=="confirmed")].itertuples():
        yield "continuous",x,BASE/"strict/10"/x.pool/x.key,BASE/(x.pool+"_targets.csv")


def run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    folder = OUT/pool
    folder.mkdir(parents=True,exist_ok=True)
    codes = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(codes),folder,marks)
    assert len(days)==1437 and set(cache)==set(codes)|{"510300"}
    clock = times(calendar())
    grid = clock[-len(days)*241:].to_numpy().reshape(-1,241)
    dips = pd.read_csv(BASE/(pool+"_decisions.csv"))
    stats = []
    incidents = []
    buys = []
    for label,x,path,source in sources(pool):
        frame = pd.read_csv(source,index_col=0,dtype=str)
        start = getattr(x,"start","20210104")
        selected = dips[dips.day.isin(frame.index)]
        limits = {}
        adds = set()
        for event in selected.itertuples():
            for day in frame.loc[event.day:event.end].index:
                limits[day] = 1. if event.confirmed and day>=event.refill else .5
            if event.confirmed and event.refill in frame.index:
                adds.add(event.refill)
        assert len(adds)==(x.adds if hasattr(x,"adds") else x.added)
        indices = days.get_indexer(pd.to_datetime(frame.index))
        assert min(indices)>=0
        result,spans,costs = trace(path,frame,x.capital,x.stress,cache,marks,days,grid[indices],limits,adds)
        assert abs(x.single_peak-result["close_peak"])<1e-8 and x.over30==result["close_days"]
        assert abs(x.minute_dd-result["minute_dd"])<1e-8 and abs(x.final-result["final"])<1e-5
        if label!="continuous":
            assert abs(x.peak_weight-result["peak"])<1e-8
        case = dict(pool=pool,label=label,start=start,capital=x.capital,stress=x.stress)
        stats.append(dict(**case,**result))
        incidents.extend(dict(**case,**s) for s in spans)
        buys.extend(dict(**case,**s) for s in costs)
    assert len(stats)==62
    for name,rows in (("results",stats),("spans",incidents),("buys",buys)):
        pd.DataFrame(rows).to_csv(folder/(name+".csv"),index=False)
    print(pool,len(incidents),len(buys),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","spans","buys"):
        filename = name+".csv"
        tables = [pd.read_csv(OUT/pool/filename,dtype={"code":str,"start":str}) for pool in POOLS]
        pd.concat(tables,ignore_index=True).to_csv(OUT/filename,index=False)
