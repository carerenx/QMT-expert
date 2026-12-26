"""Stock-level minute exposure reconstruction from executions. See V162.md."""
from collections import defaultdict
from math import floor
import numpy as np
import pandas as pd
from lot_core import reserve
from intraday_risk_core import drawdown

LINE = .30


def purchase_info(opening,targets,cash,legs,day,cache,i,stress,limits,adds,cap=None):
    buys = [x for x in legs if x.qty>0]
    if not buys:
        return {}
    sales = [x for x in legs if x.qty<0]
    retained = set(opening) & targets
    rotated = set(opening)-targets
    begin = (57 if rotated else 38)+3*int(stress)
    snapshot = begin-2
    assert all(x.minute<=snapshot for x in sales) and all(x.minute>=begin for x in buys)
    assert all(sum(x.qty for x in sales if x.code==c)==-opening[c] for c in rotated)
    liquid = cash-sum(x.qty*x.price+x.fee for x in sales)
    held = {c:opening[c]*cache[c]["bars"][i,snapshot,3] for c in retained}
    value = liquid+sum(held.values())
    ratio = limits.get(day,1.)
    if day in adds and not rotated:
        assert ratio==1.
        source = "refill"
        equal = value/5
        gaps = {c:max(0.,equal-held.get(c,0.)) for c in targets}
        scale = min(1.,liquid/sum(gaps.values())) if sum(gaps.values()) else 0.
        allowed = {c:q*scale for c,q in gaps.items()}
    else:
        source = "remaining" if retained else "fresh"
        names = sorted(targets-retained)
        equal = max(0.,ratio*value-sum(held.values()))/len(names)
        bars = np.array([cache[c]["bars"][i,snapshot] for c in names])
        references = np.array([cache[c]["reference"][i] for c in names])
        parts = reserve(list(range(len(names))),equal,bars,references,stress,.02)
        allowed = {c:parts[n] for n,c in enumerate(names)}
        if cap is not None and (retained or cap[0]=="all"):
            allowed = {c:min(q,cap[1]*value) for c,q in allowed.items()}
    info = {}
    assert sum(allowed.values())<=liquid+1e-5
    for c in {x.code for x in buys}:
        cost = sum(x.qty*x.price+x.fee for x in buys if x.code==c)
        assert 0<cost<=allowed[c]+1e-5
        info[c] = dict(source=source,buy_date=day,held=len(retained),own=opening.get(c,0),
                       liquid=liquid,base=value,equal=equal,allowed=allowed[c],cost=cost,ratio=ratio)
    return info


def crossing(q,change,price,nav,cost):
    # Undo just this code's same-minute fill, leaving other simultaneous fills in place.
    if change<=0:
        return False
    before = nav+cost-change*price
    assert before>0
    return (q-change)*price/before<=LINE and q*price/nav>LINE


def trace(path,plans,capital,stress,cache,marks,days,grid,limits,adds,cap=None):
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    legs = pd.read_csv(path/"fills.csv",dtype={"code":str})
    groups = {day:list(g.itertuples()) for day,g in legs.groupby("date")}
    assert daily.index.equals(plans.index)
    assert pd.DatetimeIndex(grid[:,0]).strftime("%Y-%m-%d").tolist()==list(plans.index)
    pending = defaultdict(float)
    position = {}
    spans = {}
    incidents = []
    held_info = {}
    previous = float(capital)
    curves = []
    largest = []
    total = 0
    buys = []
    for k,row in enumerate(daily.itertuples()):
        day = row.Index
        i = days.get_loc(day)
        targets = set(plans.loc[day])-{"cash"}
        pending[i+5] = sum(q*cache[c]["div"][i] for c,q in position.items())
        opening = {c:floor(q*cache[c]["split"][i]+1e-8) for c,q in position.items()}
        cash = previous+pending.pop(i,0.)
        due = sum(pending.values())
        sales = groups.pop(day,[])
        info = purchase_info(opening,targets,cash,sales,day,cache,i,stress,limits,adds,cap)
        codes = sorted(set(opening)|set(info))
        changes = {c:np.zeros(241,dtype=int) for c in codes}
        costs = {c:np.zeros(241) for c in codes}
        net = np.zeros(241)
        for leg in sales:
            assert marks[leg.code]["traded"][i,leg.minute]
            cost = leg.qty*leg.price+leg.fee
            net[leg.minute] += cost
            changes[leg.code][leg.minute] += leg.qty
            costs[leg.code][leg.minute] += cost
        liquid = cash-net.cumsum()
        assert liquid.min()>-1e-5
        nav = liquid+due
        quantities = {}
        amounts = {}
        position = {}
        for c in codes:
            q = opening.get(c,0)+changes[c].cumsum()
            assert q.min()>=0
            if q[-1]>0:
                position[c] = int(q[-1])
            quantities[c] = q
            amounts[c] = q*marks[c]["price"][i]
            nav += amounts[c]
        assert len(targets-set(position))==row.missing and len(set(position)-targets)==row.stranded
        assert abs(row.nav-nav[-1])<1e-5 and abs(liquid[-1]-row.cash)<1e-5 and abs(row.due-due)<1e-5
        previous = liquid[-1]
        curves.append(nav)
        maximum = np.zeros(241)
        for c in codes:
            weight = amounts[c]/nav
            maximum = np.maximum(maximum,weight)
            if c not in opening:
                spans[c] = dict(code=c,entry=day,peak=-1.,over_days=0,minutes=0)
                total += 1
            span = spans[c]
            price = marks[c]["price"][i]
            trade = np.flatnonzero(changes[c]>0)
            if len(trade):
                t = int(trade[-1])
                buys.append(dict(code=c,**info[c],price=price[t],shares=quantities[c][t],
                                 at_buy=weight[t],buy_mark=str(pd.Timestamp(grid[k,t]))))
            over = np.flatnonzero(weight>LINE)
            if len(over):
                if not span["over_days"]:
                    t = int(over[0])
                    recent = info[c] if len(trade) and trade[0]<=t else held_info[c]
                    direct = crossing(quantities[c][t],changes[c][t],price[t],nav[t],costs[c][t])
                    span.update(first=str(pd.Timestamp(grid[k,t])),first_weight=weight[t],
                                direct=direct,first_price=price[t],first_qty=quantities[c][t],**recent)
                span["over_days"] += 1
                span["minutes"] += len(over)
            t = int(weight.argmax())
            if weight[t]>span["peak"]:
                recent = info[c] if len(trade) and trade[0]<=t else held_info[c]
                span.update(peak=weight[t],peak_time=str(pd.Timestamp(grid[k,t])),peak_price=price[t],
                            peak_qty=quantities[c][t],peak_nav=nav[t],peak_buy=recent["buy_date"],
                            peak_source=recent["source"],peak_target=c in targets)
            if c in info:
                held_info[c] = info[c]
            if c not in position or k+1==len(daily):
                span["end"] = day
                incidents.append(spans.pop(c))
                held_info.pop(c)
        largest.append(maximum)
    assert not groups and not spans and total==len(incidents) and total>0
    peak = max(x["peak"] for x in incidents)
    weights = np.asarray(largest)
    assert abs(peak-weights.max())<1e-10
    closing = weights[:,-1]
    stats = dict(peak=peak,close_peak=closing.max(),close_days=int((closing>LINE).sum()),
                 over_days=int((weights.max(axis=1)>LINE).sum()),minutes=int((weights>LINE).sum()),
                 spells=total,breaches=sum(s["peak"]>LINE for s in incidents),
                 direct=sum(s.get("direct",False) for s in incidents),
                 minute_dd=drawdown(np.r_[capital,np.concatenate(curves)])[3],
                 final=curves[-1][-1],max_entry=max(x["at_buy"] for x in buys))
    return stats,incidents,buys
