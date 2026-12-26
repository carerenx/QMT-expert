# 离线分钟诊断 python Stragety/Impulse/Impulse_v135_pending.py。无实盘入口，见 V135.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V134长延迟，原限价余单额外保留1、5、10分钟，逐单核对预算与后续同股重报。只作局部压力诊断。
from collections import defaultdict
from math import floor
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from lot_core import reserve
from delayed_core import match
from exit_core import audit
from order_guard import start,prepare,active,report

OUT = ROOT/"v135"
WINDOWS = (1,5,10)


def buy_cost(gross,stress):
    if gross==0:
        return 0.
    return gross*(1.00052+.001*stress)+max(5.,.0003*gross)


def reconcile_one(x,stress,available,nxt,fills,stale,delay):
    # Each shock starts from the original order's remaining inventory or its own budget.
    buy = x.side>0
    pos = {} if buy else {x.code:int(available)}
    account = start(x.date,float(available) if buy else 0.,pos,[x.code] if buy else [],stress)
    if buy:
        account["budget"] = {x.code:float(available)}
    prepare(account,"original",x.code,x.side,x.submit,x.limit)
    report(account,"original","cancel_requested")
    assert active(account)
    total = sum(n for dt,n,px,fee in fills)
    gross = 0.
    for dt,n,px,fee in fills:
        if dt+2>11:
            continue
        report(account,"original","trade",n,str(dt),px,fee)
        gross += n*px
    assert active(account)
    report(account,"original","filled" if total==x.submit else "canceled",total)
    assert bool(active(account))==any(dt+2>11 for dt,n,px,fee in fills)
    if delay:
        assert active(account)
        try:
            prepare(account,"early",x.code,x.side,nxt.submit,nxt.limit)
        except ValueError as exc:
            assert str(exc)=="unsettled order"
        else:
            raise AssertionError("late detail bypassed")
    for dt,n,px,fee in fills:
        if dt+2>11:
            report(account,"original","trade",n,str(dt),px,fee)
            gross += n*px
    assert not active(account) and not account["halt"]
    if buy:
        assert abs(account["cash"]-available+buy_cost(gross,stress))<1e-5
    else:
        assert account["sellable"].get(x.code,0)==available-total
    if nxt:
        try:
            prepare(account,"retry",x.code,x.side,nxt.submit,nxt.limit)
        except ValueError as exc:
            assert stale and str(exc)==("cash or slot exceeded" if buy else "not sellable")
        else:
            assert not stale


def variants(x,bars,ref,tax,stress,rule,available,nxt):
    remaining = x.submit
    gross = 0.
    cost = 0.
    last = 0
    pieces = 0
    fills = []
    for dt in range(11):
        if remaining:
            req = ("",x.code,x.side,remaining,x.limit)
            qty,px,fee = match(req,bars[x.minute+dt],ref,tax,stress,rule)
            if not dt:
                assert x.qty==x.side*qty and abs(x.price-px)<1e-7 and abs(fee-x.fee)<1e-6
            if qty:
                remaining -= qty
                last = dt
                prior = gross
                gross += px*qty
                cost += px*qty+fee
                pieces += 1
                increment = buy_cost(gross,stress)-buy_cost(prior,stress)-px*qty if x.side>0 else fee
                fills.append((dt,int(qty),float(px),float(increment)))
        if dt not in WINDOWS:
            continue
        filled = x.submit-remaining
        extra = filled-abs(x.qty)
        if x.side>0:
            single = buy_cost(gross,stress)
            locked = buy_cost(x.submit*x.limit,stress)
            assert single<=locked+1e-6 and locked<=available+1e-5
            split_excess = max(0.,cost-available)
            lock_excess = max(0.,cost-locked)
            need = buy_cost(nxt.submit*nxt.limit,stress) if nxt else 0.
            stale = bool(nxt and single+need>available+1e-5)
            assert not nxt or x.qty*x.price+x.fee+need<=available+1e-5
        else:
            assert x.submit<=available and (not nxt or abs(x.qty)+nxt.submit<=available)
            single = 0.
            split_excess = 0.
            lock_excess = 0.
            stale = bool(nxt and filled+nxt.submit>available)
        assert extra>=0 and (extra or not stale)
        delay = bool(nxt and x.minute+last+2>nxt.minute)
        if abs(x.qty)<x.submit:
            reconcile_one(x,stress,available,nxt,fills,stale,delay)
        yield dict(window=dt,extra=extra,last=last,pieces=pieces,retry=nxt is not None,stale=stale,
                   delay=delay,lock_excess=lock_excess,
                   split_excess=split_excess,buy_split=cost if x.side>0 else 0.,buy_single=single)


def inspect(m,plans,mode,rule,stress):
    folder = ROOT/"v134"/mode/rule/m.pool/f"{int(stress)}_long"
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    assert daily.index.equals(plans.index)
    audit(orders,"long")
    idx = {c:j for j,c in enumerate(m.codes)}
    pos = {}
    days = {d:list(g.itertuples()) for d,g in orders.groupby("date")}
    rows = []
    batches = []
    for day,row in daily.iterrows():
        i = m.days.get_loc(day)
        pos = {c:floor(n*m.split[i,idx[c]]+1e-8) for c,n in pos.items()}
        opening = set(pos)
        wanted = set(plans.loc[day])-{"cash"}
        booked = days.pop(day,[])
        cash = {}
        spent = defaultdict(float)
        costs = defaultdict(float)
        budgets = None
        for k,x in enumerate(booked):
            j = idx[x.code]
            if x.side>0:
                before = x.cash+x.qty*x.price+x.fee
                cash.setdefault(x.minute,before)
                if budgets is None:
                    mark = (57 if opening-wanted else 38)+3*stress-2
                    slot = before/(5-len(opening & wanted))
                    names = sorted(idx[c] for c in wanted-opening)
                    budgets = reserve(names,slot,m.bars[i,mark],m.reference[i],stress,.02)
                available = budgets[j]
            else:
                available = pos[x.code]
            nxt = next((a for a in booked[k+1:] if a.code==x.code),None)
            if nxt and abs(x.qty)<x.submit:
                assert nxt.minute>=x.minute+11 and nxt.side==x.side
            for v in variants(x,m.bars[i,:,j],m.reference[i,j],m.sell_tax[i],stress,rule,available,nxt):
                if x.side>0:
                    spent[x.minute,v["window"]] += v["buy_split"]
                    costs[x.minute,v["window"]] += v["buy_single"]
                if abs(x.qty)<x.submit:
                    rows.append(dict(pool=m.pool,mode=mode,rule=rule,stress=stress,date=day,
                                     minute=x.minute,code=x.code,side=x.side,submit=x.submit,
                                     first=abs(x.qty),available=available,**v))
            if x.side>0:
                budgets[j] -= x.qty*x.price+x.fee
            pos[x.code] = pos.get(x.code,0)+x.qty
            if not pos[x.code]:
                del pos[x.code]
        for (t,w),paid in spent.items():
            assert cash[t]>=costs[t,w]-1e-5
            batches.append(dict(pool=m.pool,mode=mode,rule=rule,stress=stress,date=day,minute=t,
                                window=w,free_split=cash[t]-paid,free_single=cash[t]-costs[t,w]))
        assert abs(sum(n*m.close[i,idx[c]] for c,n in pos.items())+row.cash+row.due-row.nav)<1e-5
    assert len(rows)==3*(orders.qty.abs()<orders.submit).sum() and not days
    return rows,batches,len(orders)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True,parents=True)
    detail = []
    ledger = []
    total = 0
    for label in "ABCDEF":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021].strftime("%Y-%m-%d"))
        for stress in (False,True):
            for mode in ("orig","empty"):
                for rule in ("strict","sell"):
                    rows,batches,count = inspect(m,plans,mode,rule,stress)
                    detail.extend(rows)
                    ledger.extend(batches)
                    total += count
        print(label,total,flush=True)
    pd.DataFrame(detail).to_csv(OUT/"pending.csv",index=False)
    pd.DataFrame(ledger).to_csv(OUT/"batch.csv",index=False)
