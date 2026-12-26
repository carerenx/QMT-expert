# 离线分钟验证 python Stragety/Impulse/Impulse_v163_limits.py。无实盘入口，见V163.md。
# 宽基10点十日跌超4%优先取高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期再评。
# 有量、3至90元、涨跌绝对值低于9.3%、前20日成交额中位至少1亿。先卖后买，纯退出最多60分钟。
# 急跌先半预算，第3日收盘宽基较触发日10点转正，第4日按差额追加。比较续持或全部普通新买限25%。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from fixed_pool_core import decisions
from main_data import ROOT,times
from selection_core import calendar,market_cache,assemble_pool
from restart_core import case,window
from recovery_core import recovery
from validation_core import check_lock
from weight_core import trace

OUT = ROOT/"v163"
BASE = ROOT/"v157"
SHORT = ROOT/"v161"
POOLS = ["original","combined","turn7","E","F"]
CAP = .25


def sample(m,plans,signals,start,label):
    begin = pd.Timestamp(start+"01" if len(start)==6 else start)
    finish = plans.index[-1]+pd.Timedelta(days=1) if label=="continuous" else begin+pd.DateOffset(years=1)
    selected,limits,rounds = window(plans,signals,begin,finish)
    adds = set()
    for day,mode,i,n,hold in rounds:
        if mode=="dip" and n>=4 and recovery(m,day)>1e-12:
            adds.add(selected.index[i+3])
            for d in selected.index[i+3:i+n]:
                limits[d] = 1.
    ref = BASE/(m.pool+"_confirmed_targets.csv") if label=="continuous" else SHORT/m.pool/(start+"_targets.csv")
    targets = pd.read_csv(ref,index_col=0,dtype=str)
    assert targets.index.tolist()==selected.index.strftime("%Y-%m-%d").tolist()
    assert targets.values.tolist()==selected.values.tolist()
    return (selected,limits,rounds),targets,adds


def check_base(path,pool,label,start,capital,key):
    if label=="continuous":
        old = BASE/"strict/10"/(pool+"_confirmed")/key
    else:
        source = SHORT/"latest" if label=="latest" else SHORT
        old = source/start/str(capital)/"confirmed"/pool/key
    for name in ("daily.csv","orders.csv","fills.csv"):
        new = pd.read_csv(path/name,dtype={"code":str})
        original = pd.read_csv(old/name,dtype={"code":str})
        pd.testing.assert_frame_equal(new,original,rtol=0,atol=1e-7)


def run(pool):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    folder = OUT/pool
    folder.mkdir(parents=True,exist_ok=True)
    codes = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(codes),folder,marks)
    assert len(days)==1437 and set(cache)==set(codes)|{"510300"}==set(marks)
    clock = times(calendar())
    grid = clock[-len(days)*241:].to_numpy().reshape(-1,241)
    m = assemble_pool(pool,codes,cache,days)
    plans,signals = decisions(m)
    original = pd.read_csv(ROOT/"v162/results.csv",dtype={"start":str})
    original = original[original.pool==pool]
    results = []
    heavy = []
    purchases = []
    for (start,label),g in original.groupby(["start","label"]):
        experiment,targets,adds = sample(m,plans,signals,start,label)
        indices = days.get_indexer(experiment[0].index)
        assert min(indices)>=0
        section = grid[indices]
        limits = {str(d.date()):v for d,v in experiment[1].items()}
        refill = {str(d.date()) for d in adds}
        for x in g.itertuples():
            for rule in ("base","carry","all"):
                root = OUT/rule
                cash = x.capital
                row = case(m,experiment,root,start,cash,"confirmed",stress=x.stress,add_days=adds,
                           carry_cap=CAP if rule=="carry" else None,entry_cap=CAP if rule=="all" else None)
                key = row["key"]
                path = root/start/str(cash)/"confirmed"/pool/key
                stats,spans,buys = trace(path,targets,cash,x.stress,cache,marks,days,section,limits,refill,
                                        cap=None if rule=="base" else (rule,CAP))
                assert abs(row["final"]-stats["final"])<1e-5 and abs(row["single_peak"]-stats["close_peak"])<1e-8
                assert row["over30"]==stats["close_days"]
                if rule=="base":
                    check_base(path,pool,label,start,cash,key)
                    for metric,value in stats.items():
                        assert abs(getattr(x,metric)-value)<1e-6
                tag = dict(pool=pool,label=label,capital=cash,stress=x.stress,start=start,rule=rule)
                row.update(tag)
                row.update(stats)
                results.append(row)
                heavy.extend(dict(**tag,**s) for s in spans if s["peak"]>.3)
                purchases.extend(dict(**tag,**s) for s in buys)
        print(pool,label,start,len(results),flush=True)
    assert len(results)==186
    for name,rows in (("results",results),("heavy",heavy),("buys",purchases)):
        pd.DataFrame(rows).to_csv(folder/(name+".csv"),index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","heavy","buys"):
        filename = name+".csv"
        tables = [pd.read_csv(OUT/pool/filename,dtype={"code":str,"start":str}) for pool in POOLS]
        pd.concat(tables,ignore_index=True).to_csv(OUT/filename,index=False)
