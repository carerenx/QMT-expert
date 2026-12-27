# 离线复核 python Stragety/Impulse/check_week186.py。逐周核对，无交易，见V186.md。
from concurrent.futures import ProcessPoolExecutor
import json
import pandas as pd
from capital_core import POOLS,BASE
from check_lead185 import independent,merge
from main_data import ROOT
from selection_core import market_cache,assemble_pool

OUT = ROOT/"v186"


def watch(m,i,n):
    dates = range(i-20,i-20+n)
    order = [independent(m.codes,m.close[start:i],m.reference[start:i]) for start in dates]
    union = set(c for ranks in order for codes in ranks.values() for c in codes[:10])
    return union,merge(order[0])


def run(pool):
    folder = OUT/"audit"/pool
    folder.mkdir(exist_ok=True,parents=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    cache,days = market_cache(set(members),folder,{})
    m = assemble_pool(pool,members,cache,days)
    weekly = pd.read_csv(OUT/"weekly.csv",keep_default_na=False)
    events = pd.read_csv(OUT/"events.csv",keep_default_na=False)
    rows = weekly[weekly.pool==pool].set_index("week_start")
    target = events[events.pool==pool].set_index("day")
    earlier = pd.read_csv(ROOT/"v177"/pool/"sell/minutes.csv",keep_default_na=False,index_col="day")
    detected = earlier[(earlier["mode"].eq("jump")&earlier.left.eq(2))|(earlier["mode"].eq("dip")&earlier.left.eq(11))]
    assert len(target)==60 and target.picks.equals(detected.picks)
    calendar = days[days.year>=2021]
    weeks = calendar.to_period("W-SUN").start_time.strftime("%Y-%m-%d")
    assert list(rows.index)==weeks.unique().tolist()
    for monday,r in rows.iterrows():
        dates = calendar[weeks==monday]
        i = days.get_loc(dates[0])
        assert r["asof"]==str(days[i-1].date()) and r.sessions==len(dates) and r["last"]==str(dates[-1].date())
        names,order = watch(m,i,5)
        assert names==set(r.week.split()) and r.control.split()==order[:len(names)]
        assert r.base.split()==order[:len(r.base.split())] and r.week_size==len(names)
        if len(dates)>2:
            extra = watch(m,i+2,3)[0]-names
            assert r.updated_asof==str(dates[1].date())
        else:
            extra = set()
            assert r.updated_asof==""
        assert set(r["update"].split())==names|extra
        assert set(r.expand.split())==names|set([c for c in order if c not in names][:len(extra)])
        sample = target.loc[target.index.isin(dates.strftime("%Y-%m-%d"))]
        assert r.events==len(sample)
        for method in ("week","control","base","update","expand"):
            counts = []
            for d,item in sample.iterrows():
                index = dates.get_loc(d)+1
                assert item.week_start==monday and item.lead==index
                active = "week" if method in ("update","expand") and index<=2 else method
                missed = set(item.picks.split())-set(r[active].split())
                assert missed==set(item[method+"_miss"].split()) and item[method]==5-len(missed)
                counts.append(item[method])
            assert sum(counts)==r[method+"_hits"] and r[method+"_all"]==int(bool(counts) and min(counts)==5)
    print(pool,len(rows),len(target),flush=True)
    return len(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    prior = json.loads((ROOT/"v115/reconstruction.json").read_bytes())["prior"]
    preview = pd.read_csv(OUT/"priority.csv",dtype=str,keep_default_na=False)
    for i in range(5):
        ranks = independent(prior["codes"],prior["close"][i:],prior["reference"][i:])
        for branch in ranks:
            group = preview[branch].map(lambda s:str(i+1) in s.split())
            assert set(preview[group].code)==set(ranks[branch][:10])
    with ProcessPoolExecutor(max_workers=5) as workers:
        print("verified",sum(workers.map(run,POOLS)))
