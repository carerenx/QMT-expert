"""Offline independent reconciliation of seat-level contributions. V195, V197 and V230."""
from collections import defaultdict
from math import floor
import pandas as pd
from omission_core import CASH


def reconstruct(m,events,folder,*,formation_window=False):
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    fills = pd.read_csv(folder/"fills.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv")
    assert type(formation_window) is bool and set(orders.side).issubset({1,-1})
    if formation_window:
        assert len(events)==44 and len(daily)==1004
        assert daily.day.iloc[0]=="2021-01-06" and daily.day.iloc[-1]=="2025-03-03"
    else:
        assert len(events)==60 and len(daily)==1355
    legs = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    sales = {d:list(g.itertuples()) for d,g in orders[orders.side<0].groupby("date")}
    previous = float(CASH)
    cash = previous
    pending = defaultdict(float)
    owner = {}
    pos = {}
    pnl = defaultdict(float)
    buys = defaultdict(float)
    release_count = 0
    remaining = 0
    for r in daily.itertuples():
        day = r.day
        i = m.days.get_loc(day)
        if day in events:
            assert not remaining
            e = events[day]
            remaining = 12 if e.mode=="dip" else 3
            assert e.end==str(m.days[min(i+remaining-1,len(m.days)-1)].date())
            target = e.picks.split()
            for c in target:
                owner[c] = (day,c)
                pnl[day,c] += 0.
        if not remaining:
            target = []
        remaining = max(remaining-1,0)
        assert len(target)==r.targets
        sellable = {}
        changes = defaultdict(float)
        for c,n in pos.items():
            j = m.codes.index(c)
            net = m.div[i,j]*n
            pending[i+5] += net
            changes[c] += net-n*m.close[i-1,j]
            pos[c] = floor(n*m.split[i,j]+1e-8)
            sellable[c] = pos[c]
            if pos[c]!=n:
                release_count += 1
                if (c,day)==("600570","2022-08-18"):
                    assert pos[c]*10==n*13
                    sellable[c] = n
                else:
                    assert (c,day) in (("002030","2021-05-19"),("002881","2022-06-10"))
        cash += pending.pop(i,0.)
        for order in sales.pop(day,[]):
            assert order.code not in target and 0<=-order.qty<=order.submit<=sellable[order.code]
            sellable[order.code] += order.qty
        for f in legs.pop(day,[]):
            c = f.code
            assert (f.qty>0)==(c in target)
            pos[c] = pos.get(c,0)+f.qty
            assert pos[c]>=0 and (f.qty>0 or pos[c]>=sellable[c])
            if not pos[c]:
                del pos[c]
            changes[c] -= f.qty*f.price+f.fee
            cash -= f.qty*f.price+f.fee
            if f.qty>0:
                buys[owner[c]] += f.qty*f.price
        for c,n in pos.items():
            changes[c] += n*m.close[i,m.codes.index(c)]
        for c,value in changes.items():
            pnl[owner[c]] += value
        assert abs(sum(pending.values())-r.due)<1e-5 and abs(cash-r.cash)<1e-5
        assert abs(sum(changes.values())-r.nav+previous)<1e-5
        assert r.missing==len(set(target)-set(pos)) and r.stranded==len(set(pos)-set(target))
        previous = r.nav
    assert not legs and not sales and len(pnl)==5*len(events) and abs(sum(pnl.values())-previous+CASH)<1e-5
    return pnl,buys,release_count
