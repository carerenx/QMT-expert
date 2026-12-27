# 离线核查 python Stragety/Impulse/Impulse_v231_updates.py。无交易入口，见V231.md。
# T−11先查两池差集各三分之一，T−1只增补当时波动榜前十中的独有股。对照T−5、T−3及逐晚累加。
# 以105股完整范围的10点目标核覆盖，保持原急跌12日、急涨3日规则和账户不变。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import pandas as pd
from change_limit_core import names,watchlists,reference,HERE,PAIRS
from change_update_core import sequence,updates,trace,POLICIES
from formation_window_core import checked_market,LAST
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v231"
EXTENDED = {"original","combined","turn7"}


def forecasts(m,groups,initial):
    p = m.pool
    sides = {}
    rows = []
    timing = {}
    for pair in PAIRS:
        if p in pair.split("_"):
            other = next(k for k in pair.split("_") if k!=p)
            sides[pair] = (other,groups[p]-groups[other])
    for i in range(30,len(m.days)):
        stamp = str(m.days[i-11].date())
        if stamp<"2020-12-31":
            continue
        day = str(m.days[i].date())
        stage = "later" if day>LAST else "common"
        ranks = sequence(m,i)
        for pair,(other,unique) in sides.items():
            if stage=="later" and other not in EXTENDED:
                continue
            base,supp,first,extra = updates(ranks,unique)
            if stage=="common":
                assert initial[pair][day]==(stamp,set(base)|(groups[p]&groups[other]))
            timing[pair,day] = (first,extra)
            rows.append(dict(stage=stage,pair=pair,pool=p,other=other,day=day,stamp=stamp,
                             previous=str(m.days[i-1].date()),base=" ".join(base),
                             **{k:" ".join(codes) for k,codes in supp.items()}))
    table = pd.DataFrame(rows)
    assert not table.duplicated(["pair","day"]).any()
    assert len(table[table.stage=="common"])==996*len(sides)
    return table,timing


def targets(pool):
    sources = [reference(pool,"strict").parent]
    if pool in EXTENDED:
        sources.append(ROOT/"v193"/pool)
    logs = []
    for src in sources:
        signal = []
        for rule in ("strict","sell"):
            t = pd.read_csv(src/rule/"minutes.csv",keep_default_na=False,index_col="day")
            new = ((t["mode"]=="dip")&(t.left==11))|((t["mode"]=="jump")&(t.left==2))
            signal.append(t.loc[new,["mode","picks"]])
        pd.testing.assert_frame_equal(*signal)
        logs.append(signal[0])
    pd.testing.assert_frame_equal(logs[0],logs[-1].loc[:LAST])
    assert len(logs[0])==44 and logs[0].index[0]=="2021-01-06"
    assert len(logs[-1])==(60 if pool in EXTENDED else 44)
    return logs[-1].iloc[1:]


def run(pool):
    groups = names()
    (OUT/pool).mkdir(exist_ok=True,parents=True)
    if pool in EXTENDED:
        m = load(pool,OUT).market
    else:
        m = checked_market(pool,OUT,sorted(groups[pool]))[0]
    assert m.codes[1:]==sorted(groups[pool])
    initial = watchlists(m,groups) if pool not in EXTENDED else checked_prefix(m,groups)
    daily,timing = forecasts(m,groups,initial)
    daily.to_csv(OUT/pool/"daily.csv",index=False)
    ref = targets(pool)
    rows = []
    misses = []
    for item in daily.to_dict("records"):
        day = item["day"]
        pair = item["pair"]
        if day not in ref.index:
            continue
        mode = ref.at[day,"mode"]
        selected = set(ref.at[day,"picks"].split())
        assert len(selected)==5 and selected<=groups[pool]
        distinct = selected-groups[item["other"]]
        missing = sorted(distinct-set(item["base"].split()))
        first,extra = timing[pair,day]
        for code in missing:
            periods = trace(code,extra)
            assert (periods[0] if periods else 0)==first.get(code,0)
            misses.append(dict(stage=item["stage"],pair=pair,pool=pool,day=day,mode=mode,code=code,
                               first=first.get(code,0),leads=" ".join(map(str,periods)),last=1 in periods))
        for method in POLICIES:
            left = sorted(set(missing)-set(item[method].split()))
            rows.append(dict(stage=item["stage"],pair=pair,pool=pool,day=day,mode=mode,method=method,
                             n=len(distinct),missed=len(left),lost=" ".join(left)))
    return rows,misses


def checked_prefix(m,groups):
    # Limit only the cross-check against V222 to that version's calendar.
    from types import SimpleNamespace
    end = m.days.get_loc(LAST)+1
    prior = SimpleNamespace(pool=m.pool,codes=m.codes,days=m.days[:end],close=m.close[:end],reference=m.reference[:end])
    return watchlists(prior,groups)


def summary(results):
    daily = pd.concat([pd.read_csv(OUT/p/"daily.csv",dtype=str,keep_default_na=False) for p in names()])
    events = pd.DataFrame([r for records,_ in results for r in records])
    missing = pd.DataFrame([r for _,records in results for r in records])
    keys = ["pair","pool","day","mode"]
    prior = pd.read_csv(HERE/"V230_changes.csv",dtype=str)
    old = events[(events.stage=="common")&(events.method=="start")&(events.missed>0)]
    pd.testing.assert_frame_equal(old.set_index(keys)[["lost"]].sort_index(),prior.set_index(keys)[["lost"]].sort_index())
    assert len(events)==(43*8+16*4)*len(POLICIES) and not events.duplicated(keys+["method"]).any()
    by = ["stage","pair","pool"]
    pieces = []
    for method in POLICIES:
        calls = daily.assign(added=daily[method].str.split().str.len()).groupby(by).added.agg(["size","sum","max","mean"])
        t = events[events.method==method].groupby(by)
        table = t[["n","missed"]].sum().join(calls,validate="one_to_one")
        table["sessions"] = t.size()
        table["method"] = method
        assert len(table)==12 and (table.sessions==43).sum()==8 and (table.sessions==16).sum()==4
        pieces.append(table)
    output = pd.concat(pieces).reset_index()
    output.to_csv(OUT/"summary.csv",index=False)
    events.to_csv(OUT/"events.csv",index=False)
    missing.to_csv(OUT/"misses.csv",index=False)
    print(output.groupby(["stage","method"]).agg(seats=("n","sum"),missed=("missed","sum"),
                    largest_mean=("mean","max"),peak=("max","max")).to_string())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        summary(list(workers.map(run,names())))
