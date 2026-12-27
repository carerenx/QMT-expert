# 离线独立复核 python Stragety/Impulse/check_lead185.py。仅查排序与覆盖，无交易，见V185.md。
from concurrent.futures import ProcessPoolExecutor
import json
import math
from statistics import stdev
import pandas as pd
from capital_core import POOLS,BASE
from main_data import ROOT
from selection_core import market_cache,assemble_pool

OUT = ROOT/"v185"


def independent(codes,close,reference):
    assert len(close)==len(reference)>=10
    trend = {}
    vol = {}
    for j,c in enumerate(codes[1:],1):
        ratio = [float(p[j])/float(r[j]) for p,r in zip(close,reference,strict=True)]
        trend[c] = math.prod(ratio[:10])
        vol[c] = stdev(map(math.log,ratio))
    return dict(jump=sorted(trend,key=trend.get,reverse=True),dip=sorted(vol,key=vol.get,reverse=True))


def merge(ranks):
    return list(dict.fromkeys(c for pair in zip(ranks["dip"],ranks["jump"],strict=True) for c in pair))


def verify(pool):
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    dest = OUT/"independent"/pool
    dest.mkdir(parents=True,exist_ok=True)
    cache,days = market_cache(set(members),dest,{})
    m = assemble_pool(pool,members,cache,days)
    dates = days.strftime("%Y-%m-%d").tolist()
    routine = pd.read_csv(OUT/"checks"/pool/"daily.csv",keep_default_na=False)
    assert len(routine)==13550 and routine.day.nunique()==1355
    assert not routine.duplicated(["day","lead","method"]).any()
    for d in routine.itertuples():
        assert dates.index(d.day)-dates.index(d.asof)==d.lead and d.size==len(set(d.watch.split()))
    mapping = routine.set_index(["day","lead","method"]).watch.to_dict()
    events = pd.read_csv(OUT/"events.csv",keep_default_na=False)
    rows = events[events.pool==pool]
    earlier = pd.read_csv(ROOT/"v177"/pool/"sell/minutes.csv",keep_default_na=False,index_col="day")
    count = 0
    for (day,lead,method),group in rows.groupby(["day","lead","method"]):
        end = dates.index(day)-lead+1
        start = dates.index(day)-20 if method=="projected" else end-20
        computed = independent(m.codes,m.close[start:end],m.reference[start:end])
        order = merge(computed)
        assert len(order)==len(set(order))==len(members)
        assert len(group)==3
        for r in group.itertuples():
            assert earlier.at[day,"picks"]==r.picks and earlier.at[day,"mode"]==r.mode
            picks = set(r.picks.split())
            names = set(computed["dip"][:r.k])|set(computed["jump"][:r.k])
            assert len(picks)==5 and len(names)==r.size and names==set(r.watch.split())
            assert r.hits==len(names&picks) and picks-names==set(r.missed.split())
            assert r.single==len(picks&set(computed[r.mode][:r.k])) and r.all_five==(r.hits==5)
            assert r.equal_hits==len(picks&set(order[:r.budget])) and r.equal_all==(r.equal_hits==5)
            assert r.asof==dates[end-1] and math.isclose(r.random_hits,5*r.size/len(members))
            if r.k==10:
                assert r.watch==mapping[day,lead,method]
            count += 1
    assert count==1800
    return count


def latest():
    prior = json.loads((ROOT/"v115/reconstruction.json").read_bytes())["prior"]
    table = pd.read_csv(OUT/"conditional.csv",dtype={"code":str})
    assert len(table)==1155 and table.lead.nunique()==11
    for h,group in table.groupby("lead"):
        ranks = independent(prior["codes"],prior["close"][h-1:],prior["reference"][h-1:])
        assert group.code.tolist()==merge(ranks)
        assert group.focus.equals((group.dip<=10)|(group.jump<=10))
        for k in ranks:
            assert group.sort_values(k).code.tolist()==ranks[k]
        assert group["first"].eq(prior["dates"][h-1]).all() and group.last_jump.eq(prior["dates"][h+8]).all()


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    latest()
    with ProcessPoolExecutor(max_workers=5) as pool:
        print("verified",sum(pool.map(verify,POOLS)))
