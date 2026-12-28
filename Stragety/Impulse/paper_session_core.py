"""Offline independent order generation and simulated callbacks. V152.md, V164.md and V174.md."""
from collections import defaultdict
from math import floor,isfinite
from listing_core import release
import pandas as pd
from observation_core import VERSION
from order_journal import initialize,apply
from order_guard import refill_day,quote_age
from recovery_checkpoint import POLICIES,exposure
from journal_replay_core import quote
from rematch_core import Router


def session(db,m,i,state,indices,flat_rule="strict",*,rest_minutes=10,router_factory=None):
    day = state["day"]
    age = quote_age(state)
    if type(rest_minutes) is not int or rest_minutes not in (0,10):
        raise ValueError("invalid residual window")
    factory = Router if router_factory is None else router_factory
    router = factory(rest_minutes, early=True)
    router.begin(m,i,True,indices)
    cash = state["cash"]
    events = defaultdict(list)
    names = sorted(set(state["opening"])|set(state["targets"]))
    counts = dict(minutes=0,batches=0,repeats=0,callbacks=0)
    while not state["finished"]:
        t = state["minute"]+1
        reports = [dict(day=day,args=args) for args in events.pop(t,[])]
        data = dict(minute=t,reports=reports,quotes={c:quote(m,i,t,c,age=age) for c in names})
        result = apply(db,day,"minute",**data)
        state = result["state"]
        assert state["minute"]==t and not state["halt"]
        counts["minutes"] += 1
        counts["callbacks"] += len(reports)
        if result["created"] or reports:
            again = apply(db,day,"minute",**data)
            assert not again["created"] and not again["requests"] and again["state"]==state
            counts["repeats"] += 1
        # No t-bar is visible to the order generator. Only the simulator sees it now.
        router.advance(t,events)
        counts["batches"] += int(result["created"])
        for request in result["requests"]:
            router.place(t,request,flat_rule,events)
    orders,balance = router.close(cash)
    assert not events and abs(balance-state["cash"])<1e-5
    assert len(orders)==len(state["orders"]) and len(router.trades)==len(state["fills"])
    counts.update(pinned=int("budget_stamp" in state),extended=int(state["extended"]))
    return state,orders,router.trades,counts


def generate(db,m,schedule,policy,*,capital=30000,flat_rule="strict",verified_listings=False,formation_window=False):
    if type(verified_listings) is not bool:
        raise ValueError("invalid listing flag")
    if flat_rule not in ("strict","sell"):
        raise ValueError("unknown flat rule")
    if type(capital) not in (int,float) or not isfinite(capital) or capital<=0:
        raise ValueError("invalid starting capital")
    calendar = list(schedule)
    if type(formation_window) is not bool:
        raise ValueError("invalid formation window")
    if formation_window:
        # V230: V211/V219 common endpoint, including two initial cash days.
        assert len(calendar)==1006 and calendar[0]=="2021-01-04" and calendar[-1]=="2025-03-03"
        assert calendar==m.days[m.days.year>=2021].strftime("%Y-%m-%d").tolist()
        assert verified_listings and policy=="limited"
    else:
        assert len(calendar)==1355 and calendar[0]=="2021-01-04" and calendar[-1]=="2026-08-06"
    indices = {c:j for j,c in enumerate(m.codes)}
    cash = float(capital)
    pending = {}
    initialize(db,calendar=calendar,universe=m.codes,budget_policy=policy,stepped=True,
               listing_policy="verified" if verified_listings else None,
               day=calendar[0],cash=cash,positions={},targets=[],stress=True)
    pos = {}
    due = defaultdict(float)
    rows = []
    metrics = []
    batches = []
    trades = []
    last = None
    for day,plan in schedule.items():
        i = m.days.get_loc(day)
        goals = list(plan["targets"])
        mode = plan["mode"]
        left = 0
        if goals:
            left = (11 if mode=="dip" else 2)-(i-m.days.get_loc(plan["event"]))
        actions = {}
        pending = {c:item for c,item in pending.items() if day<item[0]}
        for c,n in pos.items():
            j = indices[c]
            net = float(m.div[i,j])
            split = float(m.split[i,j])
            if net or split!=1:
                pay = str(m.days[i+5].date()) if net else day
                actions[c] = dict(day=day,net=net,split=split,pay=pay)
                due[pay] += n*net
                pos[c] = floor(n*split+1e-8)
                if split!=1 and verified_listings:
                    first,qty = release(c,day,split,n,calendar)
                    assert c not in pending and pos[c]==n+qty
                    if first>day:
                        pending[c] = (first,qty)
        cash += due.pop(day,0.)
        sellable = pos.copy()
        for c,item in pending.items():
            sellable[c] -= item[1]
            assert sellable[c]>=0
            if not sellable[c]:
                del sellable[c]
        if last:
            account = dict(day=day,cash=cash,positions=pos,sellable=sellable.copy(),open_keys=[])
            signal = dict(version=VERSION,codes=m.codes,date=day,targets=goals,mode=mode,remaining=left)
            if policy in POLICIES and mode=="dip" and left==11:
                signal["anchor"] = quote(m,i,32,"510300")
            opening = apply(db,last,"roll",signal=signal,actions=actions,account=account)
        else:
            opening = apply(db,day,"inspect")
        assert opening["state"]["targets"]==goals and opening["state"]["budget_policy"]==policy
        assert opening["state"]["sellable"]==sellable
        state,book,legs,counts = session(db,m,i,opening["state"],indices,flat_rule)
        batches.extend(book)
        trades.extend(legs)
        for stamp,c,start,t,qty,price,fee,detail in legs:
            assert stamp==m.days[i] and start<=t<=start+10 and detail==t+2
            pos[c] = pos.get(c,0)+qty
            cash -= qty*price+fee
            assert cash>=-1e-5 and pos[c]>=0
            if qty<0:
                sellable[c] += qty
                assert sellable[c]>=0
                if not sellable[c]:
                    del sellable[c]
            if not pos[c]:
                del pos[c]
        close = dict(cash=cash,positions=pos,sellable=sellable,open_keys=[])
        if policy in POLICIES:
            additional = [x for x in legs if x[4]>0 and x[1] in state["opening"]]
            refill = refill_day(state)
            assert not additional or refill
            counts.update(refill=int(refill),extra=len(additional),decide=0,positive=0,close_repeat=0,
                          exposure=exposure(state),extra_names=len({x[1] for x in additional}))
            if mode=="dip" and left>=9:
                close["benchmark"] = dict(code="510300",day=day,minute=240,
                                           reference=float(m.reference[i,0]),close=float(m.close[i,0]))
        sealed = apply(db,day,"seal",**close)
        if "benchmark" in close:
            repeated = apply(db,day,"seal",**close)
            assert repeated==sealed
            data = sealed["state"]["recovery"]
            assert len(data["closes"])==12-left
            counts.update(close_repeat=1,decide=int(left==9),positive=int(data.get("confirmed",False)))
            assert ("confirmed" in data)==(left==9)
        assert sealed["matched"] and not sealed["unsettled"] and sealed["state"]["sealed"]
        assert abs(sum(state["claims"].values())-sum(due.values()))<1e-5
        missing = len(set(goals)-set(pos))
        stranded = len(set(pos)-set(goals))
        value = sum(n*m.close[i,indices[c]] for c,n in pos.items())
        rows.append(dict(day=day,cash=cash,due=sum(due.values()),nav=value+cash+sum(due.values()),
                         targets=len(goals),missing=missing,stranded=stranded,blocked=bool(missing and stranded),
                         waiting=state["waiting"],skipped=state["skipped"]))
        metrics.append(dict(day=day,pool=m.pool,policy=policy,orders=len(book),fills=len(legs),
                            fees=sum(v[6] for v in legs),**counts))
        last = day
    tables = dict(orders=pd.DataFrame(batches,columns="date minute code side submit limit qty price fee cash".split()),
                  fills=pd.DataFrame(trades,columns="date code start minute qty price fee detail".split()),
                  daily=pd.DataFrame(rows))
    return tables,pd.DataFrame(metrics)
