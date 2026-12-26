# 离线分钟复核 python Stragety/Impulse/Impulse_v161_launch.py。无实盘入口，见 V161.md。
# 每个起点独立空仓12个月。10点十日跌超4%优先取20日高波动五股12日，三日涨超2.5%取滞后动量五股3日。
# 有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。先卖后买，纯退出最多60分钟。
# 急跌前三日半预算，第3日收盘宽基较触发日10点转正后第4日按等权差额加仓。等待首个新信号。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from intraday_risk_core import account_window,drawdown
from recovery_core import recovery
from restart_core import window,case
from main_data import ROOT,times
from fixed_pool_core import decisions
from selection_core import market_cache,calendar,assemble_pool
from validation_core import check_lock

OUT = ROOT/"v161"
BASE = ROOT/"v157"


def variants(m,targets,half,rounds,record):
    dates = targets.index
    fixed = half.copy()
    confirmed = half.copy()
    every = set()
    chosen = set()
    for day,mode,i,n,hold in rounds:
        if mode!="dip" or n<4:
            continue
        assert dates[i]==pd.Timestamp(day)
        add = dates[i+3]
        positive = recovery(m,day)>1e-12
        assert positive==record.loc[day,"confirmed"] and add==pd.Timestamp(record.loc[day,"refill"])
        every.add(add)
        if positive:
            chosen.add(add)
        for d in dates[i+3:i+n]:
            assert half[d]==.5
            fixed[d] = 1.
            if positive:
                confirmed[d] = 1.
    return dict(full=(half,None),half=(half,None),fixed=(fixed,every),confirmed=(confirmed,chosen))


def compare_baseline(path):
    for f in ("orders.csv","fills.csv","daily.csv"):
        old = pd.read_csv(ROOT/"v148"/path/f,dtype={"code":str})
        new = pd.read_csv(OUT/path/f,dtype={"code":str})
        pd.testing.assert_frame_equal(new,old,rtol=0,atol=1e-7)


def pool_run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    names = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    folder = OUT/pool
    folder.mkdir(parents=True,exist_ok=True)
    cache,days = market_cache(set(names),folder,marks=marks)
    assert len(cache)==len(names)+1 and len(days)==1437
    m = assemble_pool(pool,names,cache,days)
    plans,signals = decisions(m)
    old = pd.read_csv(BASE/(pool+"_confirmed_targets.csv"),index_col=0,parse_dates=True,dtype=str)
    assert plans.index.equals(old.index) and plans.values.tolist()==old.values.tolist()
    record = pd.read_csv(BASE/(pool+"_decisions.csv"),index_col="day")
    clock = times(calendar())
    grid = clock[clock.year>=2021].to_numpy().reshape(-1,241)
    assert pd.DatetimeIndex(grid[:,0]).normalize().equals(plans.index)
    starts = list(pd.date_range("2021-01-01","2025-07-01",freq="QS"))
    assert len(starts)==19
    starts.append(pd.Timestamp("2025-08-07"))
    rows = []
    for begin in starts:
        latest = begin==starts[-1]
        title = begin.strftime("%Y%m%d" if latest else "%Y%m")
        dest = OUT/"latest" if latest else OUT
        targets,half,rounds = window(plans,signals,begin,begin+pd.DateOffset(years=1))
        slots = variants(m,targets,half,rounds,record)
        section = grid[plans.index.get_indexer(targets.index)]
        by_string = targets.copy()
        by_string.index = targets.index.strftime("%Y-%m-%d")
        by_string.to_csv(folder/(title+"_targets.csv"))
        for capital in (30000,10000,100000):
            for arm,config in slots.items():
                limits = config[0]
                adds = config[1]
                row = case(m,(targets,limits,rounds),dest,title,capital,arm,add_days=adds)
                path = dest/title/str(capital)/arm/pool/row["key"]
                if arm in ("half","full") and pool not in ("E","F"):
                    compare_baseline(path.relative_to(OUT))
                arrays,ledger = account_window(pool,cache,marks,days,section,path,by_string,capital)
                values = np.r_[float(capital),arrays["nav"]]
                closes = np.r_[float(capital),ledger.close.to_numpy()]
                assert abs(values[-1]-row["final"])<1e-5 and abs(drawdown(closes)[3]+row["dd"])<1e-9
                depth = drawdown(values)[3]
                assert depth>=-row["dd"]-1e-9
                row.update(latest=latest,minute_dd=depth,adds=len(adds or []),worst_minute=ledger.low_return.min(),
                           peak_weight=(arrays["largest"]/arrays["nav"]).max())
                rows.append(row)
        pd.DataFrame(rows).to_csv(folder/"results.csv",index=False)
        print("finished",pool,title,len(rows),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    keys = ["original","combined","turn7","E","F"]
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(pool_run,keys))==keys
    table = pd.concat([pd.read_csv(OUT/k/"results.csv",dtype={"start":str}) for k in keys],ignore_index=True)
    assert len(table)==1200 and not table.duplicated(["pool","start","capital","arm"]).any()
    table.to_csv(OUT/"results.csv",index=False)
