"""Independent account branches on an identical decision prefix. Offline only, V160.md."""
from collections import namedtuple
from copy import deepcopy
from itertools import combinations,product
from math import floor
import numpy as np
from delayed_core import session,DELAYS
from exit_core import separate
from rematch_core import Router
from intraday_risk_core import mark_day

Leg = namedtuple("Leg","day code start minute qty price fee detail")


def patterns(events):
    frame = events[events.complete].reset_index(drop=True)
    actual = "".join("1" if flag else "0" for flag in frame.confirmed)
    annual = frame.day.str[:4]
    choices = []
    for year in sorted(set(annual)):
        items = frame[annual==year]
        choices.append(combinations(items.index,int(items.confirmed.sum())))
    labels = []
    for assignment in product(*choices):
        chosen = set(sum(assignment,()))
        labels.append("".join("1" if k in chosen else "0" for k in range(len(frame))))
    assert len(set(labels))==len(labels) and actual in labels
    return sorted(labels),actual


def initial():
    return dict(cash=30000.,pos={},claims={},unpaid=0.,nav=30000.,peak=30000.,depth=0.,
                close_peak=30000.,close_depth=0.,orders=0,fills=0,fees=0.,stranded=0,
                missing=0,days=0,additions=0)


def split_point(labels,starts,end):
    if len(labels)==1:
        return end,None
    first = labels[0]
    last = labels[-1]
    k = next(k for k in range(len(first)) if first[k]!=last[k])
    j = next(n for n,s in enumerate(labels) if s[k]=="1")
    assert 0<j<len(labels)
    return starts[k],j


class Branches:
    def __init__(self,m,plans,events,marks,stress,old):
        self.m = m
        self.marks = marks
        self.stress = stress
        self.indices = {c:j for j,c in enumerate(m.codes)}
        self.days = [m.days.get_loc(d) for d in plans.index]
        self.targets = [[c for c in row if c!="cash"] for row in plans.values]
        self.cut = int((plans.index.year<=2025).sum())
        self.labels,self.actual = patterns(events)
        self.starts = []
        self.schedule = {}
        self.old = old
        self.verified = 0
        self.steps = 0
        self.rows = []
        assert plans.index.equals(old.index) and plans.index.is_monotonic_increasing
        for item in events.itertuples():
            k = plans.index.get_loc(item.day)
            assert plans.index[k+3]==item.refill
            entry = len(self.starts) if item.complete else None
            if item.complete:
                self.starts.append(k+3)
            for n in range(k,min(k+12,len(plans))):
                assert n not in self.schedule
                self.schedule[n] = (entry,n-k,item.confirmed)

    def decision(self,n,label):
        if n not in self.schedule:
            return 1.,False
        entry,elapsed,actual = self.schedule[n]
        if elapsed<3:
            return .5,False
        active = actual if entry is None else label[entry]=="1"
        return (1. if active else .5),bool(active and elapsed==3)

    def advance(self,state,n,label,compare):
        self.steps += 1
        assert state["days"]==n
        i = self.days[n]
        m = self.m
        targets = self.targets[n]
        goal = set(targets)
        indices = self.indices
        previous = state["pos"]
        rights = sum(q*m.div[i,indices[c]] for c,q in previous.items())
        if rights:
            state["claims"][i+5] = rights
        paid = state["claims"].pop(i,0.)
        state["unpaid"] += rights-paid
        cash = state["cash"]+paid
        opening = {c:floor(q*m.split[i,indices[c]]+1e-8) for c,q in previous.items()}
        ratio,add = self.decision(n,label)
        adding = add and set(opening)<=goal
        state["additions"] += int(add)
        orders = []
        legs = []
        pos = opening
        balance = cash
        if adding or set(opening)!=goal:
            router = Router(10,early=True)
            result,orders,waiting,skipped = session(
                m,i,{} if adding else opening,targets,cash,self.stress,DELAYS["long"],indices,
                separate,lambda names:not names,router=router,exposure=ratio,
                refill=opening if adding else None)
            balance = result["cash"]
            pos = result["positions"].copy()
            if adding:
                assert all(order[3]==1 for order in orders)
                for c,q in opening.items():
                    pos[c] = pos.get(c,0)+q
            legs = [Leg(*leg) for leg in router.trades]
        state["cash"] = balance
        state["pos"] = pos
        state["orders"] += len(orders)
        state["fills"] += len(legs)
        state["fees"] += sum(leg.fee for leg in legs)
        missing = len(goal-set(pos))
        stranded = len(set(pos)-goal)
        state["missing"] += missing
        state["stranded"] += int(stranded>0)
        codes = set(opening)|{leg.code for leg in legs}
        if codes:
            px = {c:self.marks[c]["price"][i] for c in codes}
            traded = {c:self.marks[c]["traded"][i] for c in codes}
            held,path = mark_day(opening,cash,state["unpaid"],px,traded,legs)
            assert held==pos and abs(path["cash"][-1]-balance)<1e-5
            values = path["nav"]
            running = np.maximum(state["peak"],np.maximum.accumulate(values))
            state["depth"] = max(state["depth"],float((1.-values/running).max()))
            state["peak"] = float(running[-1])
            nav = float(values[-1])
        else:
            assert not pos and not legs
            nav = balance+state["unpaid"]
            state["peak"] = max(state["peak"],nav)
            state["depth"] = max(state["depth"],1.-nav/state["peak"])
        assert balance>=-1e-5 and len(pos)<=5 and abs(state["unpaid"]-sum(state["claims"].values()))<1e-5
        state["close_peak"] = max(state["close_peak"],nav)
        state["close_depth"] = max(state["close_depth"],1-nav/state["close_peak"])
        state["nav"] = nav
        state["days"] += 1
        if n+1==self.cut:
            state["early"] = nav
            state["early_depth"] = state["depth"]
        if compare:
            record = self.old.iloc[n]
            assert abs(nav-record.nav)<1e-5 and abs(balance-record.cash)<1e-5
            assert abs(state["unpaid"]-record.due)<1e-5
            assert record.missing==missing and record.stranded==stranded
            self.verified += 1

    def walk(self,labels,begin,state):
        stop,j = split_point(labels,self.starts,len(self.days))
        assert stop>=begin
        compare = self.actual in labels
        for n in range(begin,stop):
            self.advance(state,n,labels[0],compare)
        if j is not None:
            self.walk(labels[:j],stop,deepcopy(state))
            self.walk(labels[j:],stop,state)
            return
        assert len(labels)==1 and state["days"]==len(self.days)
        result = {k:v for k,v in state.items() if k not in ("pos","claims")}
        result.update(pool=self.m.pool,stress=self.stress,pattern="s"+labels[0],actual=compare)
        self.rows.append(result)

    def run(self):
        self.walk(self.labels,0,initial())
        assert self.verified==len(self.days) and len(self.rows)==len(self.labels)
        return self.rows
