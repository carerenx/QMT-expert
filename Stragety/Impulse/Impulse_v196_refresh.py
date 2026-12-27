# 离线核查 python Stragety/Impulse/Impulse_v196_refresh.py。无实盘入口，见V196.md。
# 周前五日双榜各前十并集，每晚用最新20日历史和成交额中位至少1亿元限制，补双榜前五或前十。
# 十点ETF十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。3至90元、有量、
# 涨跌绝对值低于9.3%。检查所有原有递补，不按名单截断，不产生订单。
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import pandas as pd
from capital_core import POOLS
from lead_order_core import lists
from main_data import ROOT
from omission_core import load
from priority_core import feasible,rankings
from weekly_order_core import week_groups,prepare

OUT = ROOT/"v196"


def top(ranks,k):
    return set(ranks["dip"][:k])|set(ranks["jump"][:k])


def input_at(m,i,amounts):
    assert i>=20
    return dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                turnover=amounts[i-20:i])


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    dates = m.days.strftime("%Y-%m-%d").tolist()
    weeks = week_groups(dates[dates.index("2021-01-04"):])
    source = pd.read_csv(ROOT/"v186/weekly.csv",keep_default_na=False)
    weekly = source[source.pool==pool].set_index("week_start")
    seats = pd.read_csv(ROOT/"v194/seats.csv",dtype={"code":str})
    seat = seats[seats.pool==pool].set_index(["rule","day","code"])
    rounds = {d:mode for d,mode,_,_,_ in inputs.experiment[2]}
    amounts = m.amount.to_numpy()
    events = []
    work = []
    misses = []
    for monday,sessions in weeks.items():
        first = dates.index(sessions[0])
        initial = input_at(m,first,amounts)
        before = prepare(m.codes,initial["close"],initial["reference"],5)
        assert before["week"]==weekly.at[monday,"week"].split() and dates[first-1]==weekly.at[monday,"asof"]
        fixed = set(before["week"])
        five = fixed.copy()
        ten = fixed.copy()
        union = set()
        for h,day in enumerate(sessions):
            i = first+h
            assert dates[i]==day and dates[i-1]<day
            prior = input_at(m,i,amounts)
            ranks = rankings(prior)
            today = top(ranks,10)
            extra = today-ten
            mini = top(ranks,5)-five
            five.update(mini)
            ten.update(extra)
            union.update(today)
            assert fixed<=five<=ten and ten==fixed|union
            work.append(dict(pool=pool,monday=monday,day=day,asof=dates[i-1],week=len(fixed),plus5=len(five),
                             plus10=len(ten),night=len(today),cumulative=len(union),extra=len(extra),
                             mini=len(mini),new=" ".join(sorted(extra)),list10=" ".join(sorted(ten))))
            if day not in rounds:
                continue
            mode = rounds[day]
            order = ranks[mode]
            eligible = inputs.ranking[day]
            goals = eligible[:5]
            boundary = order.index(goals[-1])+1
            prefix = order[:boundary]
            known = dict(zip(m.codes,m.reference[i],strict=True))
            viable = feasible(prefix,known)
            assert [c for c in prefix if c in eligible]==[c for c in viable if c in eligible]==goals
            for method,watch in (("week",fixed),("plus5",five),("plus10",ten),("night",today)):
                lost = [c for c in goals if c not in watch]
                unchecked = [c for c in prefix if c not in watch]
                possible = [c for c in viable if c not in watch]
                assert set(lost)<=set(possible)<=set(unchecked)
                item = dict(pool=pool,day=day,mode=mode,method=method,depth=boundary,verified=len(viable),
                            missed=len(lost),unchecked=len(unchecked),possible=len(possible),
                            missing=" ".join(lost),need=" ".join(unchecked),check=" ".join(possible))
                for rule in ("strict","sell"):
                    item[rule] = sum(seat.at[(rule,day,c),"pnl"] for c in lost)
                events.append(item)
            full = lists(m.codes,prior["close"],prior["reference"],1)[mode]
            for c in goals:
                is_missing = c not in fixed
                assert is_missing==seat.at[("strict",day,c),"week"]
                if not is_missing:
                    continue
                project = before["ranks"][h][mode].index(c)+1
                raw = full.index(c)+1
                rank = order.index(c)+1
                assert project>10 and raw>=rank>=goals.index(c)+1
                misses.append(dict(pool=pool,day=day,mode=mode,lead=h+1,code=c,projection=project,raw=raw,
                                   ranked=rank,final=goals.index(c)+1,plus5=c in five,plus10=c in ten,night=c in today))
    assert len(events)==240 and len(work)==1355
    return work,events,misses


def preview():
    raw = (ROOT/"v115/reconstruction.json").read_bytes()
    assert sha256(raw).hexdigest()=="eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
    prior = json.loads(raw)["prior"]
    assert prior["dates"][-1]=="2026-12-25"
    week = prepare(prior["codes"],prior["close"],prior["reference"],5)["week"]
    assert week==pd.read_csv(ROOT/"v186/priority.csv",dtype=str).code.tolist()
    records = []
    for bound in ("turnover","upper"):
        order = rankings(dict(prior,upper=prior[bound]))
        for mode in ("dip","jump"):
            for rank,c in enumerate(order[mode],1):
                records.append(dict(bound=bound,mode=mode,rank=rank,code=c,weekly=c in week,
                                    extra=c not in week and rank<=10))
    pd.DataFrame(records).to_csv(OUT/"preview.csv",index=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        parts = list(workers.map(run,POOLS))
    for k,name in enumerate(("daily","events","misses")):
        table = pd.DataFrame([row for group in parts for row in group[k]])
        table.to_csv(OUT/(name+".csv"),index=False)
        if name=="events":
            assert len(table)==1200 and not table.duplicated(["pool","method","day"]).any()
            summary = table.groupby(["pool","method"]).agg(missed=("missed","sum"),incomplete=("missed","any"),
                         checks=("unchecked","sum"),possible=("possible","sum"),strict=("strict","sum"),sell=("sell","sum"))
            summary["miss_rounds"] = table[table.missed>0].groupby(["pool","method"]).size().reindex(summary.index,fill_value=0)
            summary["check_rounds"] = table[table.unchecked>0].groupby(["pool","method"]).size().reindex(summary.index,fill_value=0)
            summary["possible_rounds"] = table[table.possible>0].groupby(["pool","method"]).size().reindex(summary.index,fill_value=0)
            summary.to_csv(OUT/"summary.csv")
            print(summary.loc["original"].to_string())
    preview()
