# 离线核验 python Stragety/Impulse/Impulse_v129_callbacks.py。只生成模拟意图，无账户连接，见 V129.md。
# V81十日跌超4%优先波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元且涨跌绝对值低于9.3%、有量。
# V128买入前两根快照预留一手加2%，先卖后买各20分钟。回报未齐时禁止重报。
from collections import defaultdict
from copy import deepcopy
from math import floor
import json
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from order_guard import start,report,free_cash,active,reconcile,guard,number
from paper_core import propose
from lot_core import independent

OUT = ROOT/"v129"


def batch(account,minute,codes,quotes):
    guard(not active(account) and not account["halt"],"unresolved account")
    sales = set(account["opening"])-set(account["targets"])
    begin = (57 if sales else 38)+3*account["stress"]
    names = sorted(set(account["targets"])-set(account["opening"]),key=codes.index)
    if (begin<=minute<begin+20 and names and not sales.intersection(account["positions"])
            and account["budget"] is None):
        guard(minute==begin,"missed budget snapshot")
        ref = []
        bars = np.zeros((len(names),5))
        for i,c in enumerate(names):
            q = quotes[c]
            guard(q["code"]==c and q["day"]==account["day"] and q["minute"]==minute-2,"stale")
            guard(all(number(q[k]) and q[k]>0 for k in ("reference","close"))
                  and number(q["volume"]) and q["volume"]>=0,"bad quote")
            ref.append(q["reference"])
            bars[i,3] = q["close"]
            bars[i,4] = q["volume"]
        slot = account["cash"]/(5-len(account["positions"]))
        values = independent(list(range(len(names))),slot,bars,np.asarray(ref),account["stress"],.02)
        account = deepcopy(account)
        account["budget"] = {c:float(values[i]) for i,c in enumerate(names)}
        guard(sum(account["budget"].values())<=account["cash"]+1e-6,"budget exceeded")
    return propose(account,minute,codes,quotes,2)


def split_extra(qty,price):
    """Hypothetical separate minimum commissions on 100 and remaining shares."""
    if qty<=100:
        return 0.
    first = max(5.,.0003*price*100)
    second = max(5.,.0003*price*(qty-100))
    return first+second-max(5.,.0003*price*qty)


def fee_stress(account,expected):
    # Local shocks only. Do not compound alternative fees into the original ledger.
    extra = 0.
    triggered = 0
    offenders = 0
    buys = 0
    for x in expected:
        if x.side<0:
            continue
        buys += 1
        increment = split_extra(x.submit,x.limit)
        extra += increment
        limit_cost = x.submit*x.limit
        reserved = limit_cost*(1.00052+.001*account["stress"])+max(5.,.0003*limit_cost)
        if reserved+increment>account["budget"][x.code]+1e-6:
            triggered += 1
        if x.qty*x.price+x.fee+split_extra(x.qty,x.price)>account["budget"][x.code]+1e-6:
            offenders += 1
    return buys,triggered,offenders,extra


def deliver(account,key,x,early):
    qty = abs(x.qty)
    terminal = "filled" if qty==x.submit else "canceled"
    if qty<x.submit:
        blocked = free_cash(account)
        report(account,key,"cancel_requested")
        report(account,key,"cancel_failed")
        assert key in active(account) and free_cash(account)==blocked
    if early:
        report(account,key,terminal,qty)
        if qty:
            assert key in active(account)
    if qty:
        pieces = [100,qty-100] if qty>100 else [qty]
        for i,size in enumerate(pieces):
            fee = x.fee if i==len(pieces)-1 else 0.
            args = (key,"trade",size,f"{key}/{i}",x.price,fee)
            report(account,*args)
            if i<len(pieces)-1 or not early:
                assert key in active(account)
            state = deepcopy(account)
            report(account,*args)
            assert account==state
    report(account,key,terminal,qty)
    report(account,key,terminal,qty)
    assert key not in active(account)


def run(m,stress):
    folder = ROOT/"v128"/m.pool/f"{int(stress)}_buffer"
    plans = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,dtype=str)
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    assert plans.index.equals(daily.index) and len(daily)==1355
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    history = {k:list(g.itertuples()) for k,g in orders.groupby(["date","minute"])}
    positions = {}
    cash = 30000.
    pending = defaultdict(float)
    indices = {c:j for j,c in enumerate(m.codes)}
    rows = []
    for day,row in plans.iterrows():
        i = m.days.get_loc(day)
        pending[i+5] = sum(n*m.div[i,indices[c]] for c,n in positions.items())
        cash += pending.pop(i,0.)
        opening = {c:floor(n*m.split[i,indices[c]]+1e-8) for c,n in positions.items()}
        targets = [c for c in row if c!="cash"]
        account = start(day,float(cash),opening,targets,stress)
        positions = opening.copy()
        sellable = opening.copy()
        minimum = float(cash)
        tight = minimum
        counts = dict(attempts=0,partial=0,zero=0,split=0,early=0,late=0,
                      buys=0,limit_excess=0,paid_excess=0,cash_excess=0)
        if set(opening)!=set(targets):
            for minute in range(37,80):
                quotes = {}
                for c in set(opening)|set(targets):
                    j = indices[c]
                    prev = m.bars[i,minute-2,j]
                    quotes[c] = dict(code=c,day=day,minute=minute-2,reference=float(m.reference[i,j]),
                                     close=float(prev[3]),volume=float(prev[4]))
                account,proposed = batch(account,minute,m.codes,quotes)
                minimum = min(minimum,free_cash(account))
                expected = history.pop((day,minute),[])
                assert len(expected)==len(proposed),(m.pool,day,minute,expected,proposed)
                if expected:
                    buys,triggered,offenders,extra = fee_stress(account,expected)
                    counts["buys"] += buys
                    counts["limit_excess"] += triggered
                    counts["paid_excess"] += offenders
                    counts["cash_excess"] += int(free_cash(account)+1e-6<extra)
                    tight = min(tight,free_cash(account)-extra)
                for request,x in zip(proposed,expected):
                    assert request[1:]==(x.code,x.side,x.submit,x.limit),(day,minute,request,x)
                    early = counts["attempts"]%2==0
                    counts["attempts"] += 1
                    counts["partial"] += int(0<abs(x.qty)<x.submit)
                    counts["zero"] += int(x.qty==0)
                    counts["split"] += int(abs(x.qty)>100)
                    counts["early" if early else "late"] += int(x.qty!=0)
                    deliver(account,request[0],x,early)
                    if x.qty:
                        positions[x.code] = positions.get(x.code,0)+x.qty
                        if not positions[x.code]:
                            del positions[x.code]
                        if x.qty<0:
                            sellable[x.code] += x.qty
                            if not sellable[x.code]:
                                del sellable[x.code]
                    assert abs(account["cash"]-x.cash)<1e-5
                if proposed:
                    account = json.loads(json.dumps(account,allow_nan=False))
                    assert not batch(account,minute,m.codes,quotes)[1]
        cash = account["cash"]
        assert reconcile(account,float(daily.loc[day,"cash"]),positions,sellable,[])
        nav = cash+sum(pending.values())+sum(n*m.close[i,indices[c]] for c,n in positions.items())
        assert abs(nav-daily.loc[day,"nav"])<1e-5
        rows.append(dict(pool=m.pool,stress=stress,day=day,minimum=minimum,tight=tight,**counts))
    assert not history and sum(r["attempts"] for r in rows)==len(orders)
    assert sum(r["buys"] for r in rows)==int((orders.side==1).sum())>0
    print(m.pool,stress,len(orders),flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    rows = []
    for label in "ABCDEF":
        data = market(label)
        for stress in (True,False):
            rows.extend(run(data,stress))
    pd.DataFrame(rows).to_csv(OUT/"checks.csv",index=False)
