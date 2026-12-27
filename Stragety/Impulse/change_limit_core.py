"""V230. Offline paired comparison of the full scope and V222's preplanned change list."""
from pathlib import Path
import pandas as pd
from change_watch_core import prepare,priorities
from formation_window_core import members,FIRST
from main_data import ROOT
from priority_core import rankings

PAIRS = ["original_"+p for p in ("combined","turn7","turnover","blend")]
HERE = Path(__file__).resolve().parent


def names():
    base = pd.read_csv(HERE/"V219_pools.csv",dtype=str)
    codes = {p:set(base[p]) for p in base}
    codes.update(original=set(members("original")),combined=set(members("combined")))
    assert codes["original"]==set(pd.read_csv(HERE/"original105.csv",dtype=str).code)
    checking = pd.read_csv(HERE/"V210_pools.csv",dtype=str)
    for p in ("combined","turnover","turn7"):
        assert codes[p]==set(checking[p])
    assert all(len(s)==105 for s in codes.values())
    return codes


def reference(pool,rule):
    return ROOT/("v219" if pool=="blend" else "v211")/pool/rule


def watchlists(m,groups):
    p = m.pool
    distinct = {}
    for pair in PAIRS:
        if p in pair.split("_"):
            other = next(k for k in pair.split("_") if k!=p)
            distinct[pair] = groups[p]-groups[other]
    data = pd.read_csv(ROOT/"v222/watch.csv",keep_default_na=False)
    data = data[(data.pool==p)&(data.cap==105)&data.pair.isin(distinct)]
    saved = data.set_index(["pair","day"])
    assert saved.index.is_unique and len(saved)==996*len(distinct)
    scopes = {pair:{} for pair in distinct}
    for day,stamp,ranks in prepare(m):
        assert m.days.get_loc(day)-m.days.get_loc(stamp)==11
        for pair,unique in distinct.items():
            picked = priorities(ranks,unique)[105]
            item = saved.loc[(pair,day)]
            assert item["asof"]==stamp and item.watch.split()==picked
            scopes[pair][day] = (stamp,(groups[p]-unique)|set(picked))
    assert all(len(entries)==996 for entries in scopes.values())
    return scopes


def choices(order,allowed):
    assert len(order)==len(set(order))
    active = [c for c in order if c in allowed]
    assert len(active)>=5
    picks = active[:5]
    removed = sorted(set(order[:5])-set(picks))
    added = [c for c in picks if c not in order[:5]]
    assert len(removed)==len(added)
    return picks,removed,added,len(active)


def eligible(m,i,mode):
    info = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                turnover=m.amount.iloc[i-20:i].to_numpy())
    result = []
    for code in rankings(info)[mode]:
        j = m.codes.index(code)
        price = m.bars[i,30,j,3]
        if 3<price<90 and m.bars[i,30,j,4]>0 and abs(price/m.reference[i,j]-1)<.093:
            result.append(code)
    return result


def plan(m,log,pair,scope):
    dates = m.days[m.days.year>=2021].strftime("%Y-%m-%d").tolist()
    assert dates[2:]==log.index.tolist() and dates[2]==FIRST
    schedule = {day:dict(mode="cash",targets=[],event=None) for day in dates}
    events = []
    for k,day in enumerate(dates[2:],2):
        mode = log.at[day,"mode"]
        left = log.at[day,"left"]
        if mode=="cash":
            assert not log.at[day,"picks"] and not schedule[day]["targets"]
            continue
        assert mode in ("dip","jump")
        length = 12 if mode=="dip" else 3
        if left!=length-1:
            assert schedule[day]["targets"]
            continue
        ranked = eligible(m,m.days.get_loc(day),mode)
        if pair=="full" or day==FIRST:
            assert day not in scope
            stamp = ""
            allowed = set(m.codes[1:])
        else:
            stamp,allowed = scope[day]
        picks,lost,added,count = choices(ranked,allowed)
        for offset in range(length):
            current = dates[k+offset]
            assert not schedule[current]["targets"] and log.at[current,"mode"]==mode
            assert log.at[current,"left"]==length-1-offset and log.at[current,"picks"].split()==ranked[:5]
            schedule[current] = dict(mode=mode,targets=picks,event=day)
        events.append(dict(pair=pair,pool=m.pool,day=day,mode=mode,asof=stamp,size=len(allowed),eligible=count,
                           lost=" ".join(lost),added=" ".join(added),picks=" ".join(picks)))
    assert len(events)==44
    targets = pd.DataFrame([schedule[d]["targets"] or ["cash"]*5 for d in dates[2:]],index=log.index)
    return schedule,targets,events
