"""Capital-only replays of V163's limited portfolio. See V166.md."""
import pandas as pd
from fixed_pool_core import decisions
from main_data import ROOT,times
from selection_core import calendar,market_cache,assemble_pool
from restart_core import case,window
from recovery_core import recovery
from validation_core import check_lock
from weight_core import trace

POOLS = ["original","combined","turn7","E","F"]
BASE = ROOT/"v157"


def windows():
    dates = pd.date_range("2021-01-01","2025-07-01",freq="QS")
    yield "20210104","continuous"
    for date in dates:
        yield date.strftime("%Y%m"),"quarter"
    yield "20250807","latest"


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
    ref = BASE/(m.pool+"_confirmed_targets.csv") if label=="continuous" else ROOT/"v161"/m.pool/(start+"_targets.csv")
    targets = pd.read_csv(ref,index_col=0,dtype=str)
    assert targets.index.tolist()==selected.index.strftime("%Y-%m-%d").tolist()
    assert targets.values.tolist()==selected.values.tolist()
    return (selected,limits,rounds),targets,adds


def folder(root,start,capital,pool,key):
    return root/start/str(capital)/"confirmed"/pool/key


def compare(path,ref,dates=None):
    for file in ("orders.csv","fills.csv","daily.csv"):
        new = pd.read_csv(path/file,dtype={"code":str})
        old = pd.read_csv(ref/file,dtype={"code":str})
        if dates is not None:
            new = new.loc[new.iloc[:,0].isin(dates)].reset_index(drop=True)
            assert old.iloc[:,0].isin(dates).all()
        pd.testing.assert_frame_equal(new,old,check_dtype=False,rtol=0,atol=1e-7)


def check_history(row,path,experiment):
    key = row["key"]
    cash = row["capital"]
    pool = row["pool"]
    if cash==30000 or (cash==100000 and row["label"]!="continuous"):
        ref = folder(ROOT/"v163/all",row["start"],cash,pool,key)
        compare(path,ref)
        return "v163"
    if row["stress"]:
        day,mode,i,n,hold = experiment[2][0]
        assert n==hold
        ref = folder(ROOT/"v165",day,cash,pool,key)
        compare(path,ref,experiment[0].index[i:i+n].strftime("%Y-%m-%d"))
        return "v165"
    return "independent"


def replay(pool,root,amounts,*,verify=False,regular=True):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    directory = root/pool
    directory.mkdir(exist_ok=True,parents=True)
    codes = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(codes),directory,marks)
    assert len(days)==1437 and set(cache)==set(codes)|{"510300"}==set(marks)
    clock = times(calendar())
    grid = clock[-len(days)*241:].to_numpy().reshape(-1,241)
    m = assemble_pool(pool,codes,cache,days)
    plans,signals = decisions(m)
    results = []
    for start,label in windows():
        experiment,targets,adds = sample(m,plans,signals,start,label)
        indices = days.get_indexer(experiment[0].index)
        assert min(indices)>=0
        section = grid[indices]
        limits = {str(d.date()):v for d,v in experiment[1].items()}
        refill = {str(d.date()) for d in adds}
        modes = (True,False) if label=="continuous" and regular else (True,)
        for stress in modes:
            for cash in amounts:
                row = case(m,experiment,root,start,cash,"confirmed",stress=stress,add_days=adds,entry_cap=.25)
                path = folder(root,start,cash,pool,row["key"])
                stats,spans,buys = trace(path,targets,cash,stress,cache,marks,days,section,limits,refill,
                                        cap=("all",.25))
                assert abs(row["final"]-stats["final"])<1e-5
                assert abs(row["single_peak"]-stats["close_peak"])<1e-8 and row["over30"]==stats["close_days"]
                assert all(b["cost"]<=b["base"]*.25+1e-5 for b in buys)
                daily = pd.read_csv(path/"daily.csv",index_col="day")
                assert daily.index.equals(targets.index)
                first = daily.loc[[v[0] for v in experiment[2]]]
                exposure = 1.-(daily.cash+daily.due)/daily.nav
                assert exposure.between(-1e-8,1+1e-8).all()
                row.update(stats)
                row.update(label=label,first_full=int(first.missing.eq(0).sum()),adds=len(adds),
                           fee_rate=row["fees"]/cash,invested=exposure.mean(),
                           active=exposure[daily.targets.eq(5)].mean(),
                           worst_close=daily.nav.div(daily.nav.shift(fill_value=cash)).min()-1,
                           target_fraction=1.-row["lost"]/row["target_days"])
                if verify:
                    row["ref"] = check_history(row,path,experiment)
                if label!="continuous":
                    row.pop("cagr")
                results.append(row)
        print(pool,label,start,len(results),flush=True)
    assert len(results)==(21+int(regular))*len(amounts)
    pd.DataFrame(results).to_csv(directory/"results.csv",index=False)
    return pool
