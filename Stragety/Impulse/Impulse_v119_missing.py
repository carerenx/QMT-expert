# 离线核验 python Stragety/Impulse/Impulse_v119_missing.py。无交易，见 V119.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点有量、3至90元、涨跌绝对值低于9.3%。逐一遮蔽报价并核对V109旧仓。
from math import floor
import numpy as np
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from priority_core import rankings,resolve_prefix,request_order
from observation_core import VERSION,observe

OUT = ROOT/"v119"


def classify(missing,prefix,opening,target):
    """Historical attribution only, not authorization to trade."""
    if "510300" in missing:
        return "etf"
    if missing & (opening-target):
        return "exit"
    if missing & prefix:
        return "selection"
    if missing & target:
        return "carry"
    return "unaffected"


def inventory(m,stress):
    folder = ROOT/"v109"/m.pool/f"{int(stress)}_2"
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    groups = {day:g for day,g in orders.groupby("date")}
    pos = {}
    index = {c:i for i,c in enumerate(m.codes)}
    result = {}
    for day,row in daily.iterrows():
        i = m.days.get_loc(day)
        pos = {c:floor(n*m.split[i,index[c]]+1e-8) for c,n in pos.items()}
        opening = set(pos)
        submitted = set()
        sold = set()
        if day in groups:
            for a in groups[day].itertuples():
                if a.side<0:
                    submitted.add(a.code)
                    if a.qty<0:
                        sold.add(a.code)
                pos[a.code] = pos.get(a.code,0)+a.qty
                assert pos[a.code]>=0
                if pos[a.code]==0:
                    del pos[a.code]
        assert submitted<=opening
        value = sum(n*m.close[i,index[c]] for c,n in pos.items())
        assert abs(value+row.cash+row.due-row.nav)<1e-5
        assert len(pos)==row.targets-row.missing+row.stranded
        result[day] = (opening,submitted,sold)
    return result


def run(label):
    m = market(label)
    codes = m.codes
    universe = set(codes[1:])
    days = m.days.strftime("%Y-%m-%d").tolist()
    assert days[0]>="2020-01-01" and days[-1]=="2026-08-06"
    holdings = {s:inventory(m,s) for s in (False,True)}
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
    assert all(list(h)==list(expected.index) for h in holdings.values())
    amount = m.amount.to_numpy()
    state = dict(date=days[20],codes=codes,version=VERSION,mode="cash",remaining=0,targets=[])
    rows = []
    for i in range(21,len(days)):
        day = days[i]
        prior = dict(codes=codes,dates=days[i-20:i],close=m.close[i-20:i],reference=m.reference[i-20:i],turnover=amount[i-20:i])
        previous = state["targets"]
        ranks = rankings(prior)
        queued = {s:request_order(codes,h[day][0],previous,ranks) for s,h in holdings.items() if day in h}
        stamp = day+"T10:00:00+08:00"
        px = m.bars[i,30,:,3]
        volume = m.bars[i,30,:,4]
        ref = m.reference[i]
        quote = dict(codes=codes,complete=True,time=stamp,bar_times=[stamp]*len(codes),close=px,volume=volume,reference=ref)
        obs = observe(codes,days[i-20:i+1],prior,state,quote)
        state = obs["state"]
        if day<"2021-01-01":
            continue
        assert state["targets"]==[c for c in expected.loc[day] if c!="cash"]
        target = set(state["targets"])
        prefix = set()
        trigger = obs["action"]=="evaluate" and (obs["long_move"]<-.04 or obs["short_move"]>.025)
        if trigger:
            assert target, "trigger without eligible names requires full ranking check"
            order = ranks[state["mode"]]
            def valid(c):
                j = codes.index(c)
                return bool(3<px[j]<90 and volume[j]>0 and abs(px[j]/ref[j]-1)<.093)
            selected = resolve_prefix(order,valid)
            assert selected["targets"]==state["targets"]
            prefix = set(order[:selected["depth"]])
            for c in universe:
                trial = resolve_prefix(order,lambda x:None if x==c else valid(x))
                assert bool(trial["review"])==(c in prefix)
                if not trial["review"]:
                    assert trial["targets"]==state["targets"]
        for stress,history in holdings.items():
            opening,submitted,sold = history[day]
            exits = opening-target
            assert submitted<=exits
            required = prefix|opening|target
            priority = queued[stress]
            assert priority[0]==codes[0] and sorted(priority)==sorted(codes)
            assert opening<=set(priority[1:6])
            def needed(queue):
                return max((queue.index(c) for c in required),default=0)
            counts = dict(exit=0,selection=0,carry=0,unaffected=0)
            for c in universe:
                counts[classify({c},prefix,opening,target)] += 1
            assert counts["unaffected"]==len(universe-required)
            rows.append(dict(pool=label,day=day,stress=stress,action=obs["action"],mode=state["mode"],
                             original_depth=needed(codes),priority_depth=needed(priority),
                             directed_depth=needed(request_order(codes,opening,previous,ranks,state["mode"] if trigger else None)),
                             stocks=len(universe),required=len(required),ranking=len(prefix),
                             outside=len(exits-prefix),overlap=len(exits&prefix),
                             outside_submitted=len(submitted-prefix),outside_filled=len(sold-prefix),
                             cash_exits=len(exits) if not target else 0,
                             exit_codes=" ".join(sorted(exits)),critical=" ".join(sorted(required)),**counts))
    assert len(rows)==2710
    print(label,len(rows),flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    table = pd.DataFrame([r for label in "ABCDEF" for r in run(label)])
    table.to_csv(OUT/"days.csv",index=False)
    table.groupby(["stress","pool"])[["stocks","required","ranking","exit","outside","outside_submitted","outside_filled","cash_exits","carry","unaffected"]].sum().to_csv(OUT/"summary.csv")
