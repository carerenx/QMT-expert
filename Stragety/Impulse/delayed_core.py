"""Offline delayed event simulation. See V130.md and V131.md."""
from collections import defaultdict
from functools import partial
from math import floor
from types import SimpleNamespace
import numpy as np
import pandas as pd
from buffered_core import batch
from lot_core import reserve
from main_data import ROOT
from order_guard import active,free_cash,report,start
from verify92 import verify

DELAYS = dict(base=(1,1),cancel=(1,6),detail=(2,6),long=(2,11))


def match(request,bar,reference,tax,stress,flat_rule="strict"):
    key,code,side,submit,limit = request
    high = bar[1]
    low = bar[2]
    if flat_rule not in ("strict","sell","both"):
        raise ValueError("invalid flat rule")
    if bar[4]<=0 or bar[5]<=0:
        return 0,0.,0.
    if high==low and abs(bar[3]/reference-1)>.045:
        if flat_rule=="strict" or (side>0 and flat_rule=="sell") or side*(bar[3]-reference)>=0:
            return 0,0.,0.
    avg = bar[5]/bar[4]
    if not low-.011<=avg<=high+.011:
        return 0,0.,0.
    px = float((high if side==1 else low) if stress else min(high,max(low,avg)))
    if side*(px-limit)>1e-9:
        return 0,0.,0.
    cap = int(bar[4]*(.01 if stress else .02))
    qty = submit if cap>=submit else cap//100*100
    if not qty:
        return 0,0.,0.
    gross = px*qty
    fee = max(5.,gross*.0003)+gross*(.00052+(float(tax) if side<0 else 0.)+(.001 if stress else 0.))
    return qty,px,fee


def queue(events,t,request,fill,delays):
    detail,cancel = delays
    key,code,side,submit,limit = request
    qty,price,fee = fill
    if qty:
        events[t+detail].append((key,"trade",qty,key,price,fee))
    if qty<submit:
        events[t+1].append((key,"cancel_requested"))
        events[t+cancel].append((key,"canceled",qty))
    else:
        events[t+1].append((key,"filled",qty))


def session(m,i,opening,targets,cash,stress,delays,indices,unsettled_sell=None,extension=None,
            carry_cap=None,flat_rule="strict",flat_codes=None,router=None,exposure=1.,shortage=None,
            refill=None,entry_cap=None):
    day = str(m.days[i].date())
    account = start(day,float(cash),opening,targets,stress)
    if refill is not None:
        assert not opening and set(refill)<=set(targets) and len(targets)==5
        assert carry_cap is None and shortage is None and exposure==1.
    events = defaultdict(list)
    orders = []
    waiting = 0
    skipped = False
    selling = set(opening)-set(targets)
    buy = (57 if selling else 38)+3*stress
    names = set(opening)|set(targets)
    if set(opening)==set(targets):
        return account,orders,waiting,skipped
    extended = False
    stop = 100 if extension is not None else 80
    if router is not None:
        assert delays==DELAYS["long"]
        router.begin(m,i,stress,indices)
    for t in range(37,stop+max(delays)+int(router is not None)):
        for args in events.pop(t,[]):
            report(account,*args)
        if router is not None:
            router.advance(t,events)
        pending = active(account)
        if t==buy and selling and extension is not None:
            extended = bool((pending or selling.intersection(account["positions"])) and extension(targets))
            if extended and set(targets)-set(opening):
                skipped = True
        if extended:
            if t>=buy+40 or not selling.intersection(account["positions"]):
                continue
            waiting += int(bool(pending))
        elif t>=buy+20 or skipped:
            continue
        elif pending:
            waiting += 1
            if t==buy and set(targets)-set(opening):
                skipped = True
            if t>=buy or not selling or unsettled_sell is None:
                continue
        if not extended and t>=buy and selling.intersection(account["positions"]):
            continue
        quotes = {}
        for c in names:
            j = indices[c]
            prev = m.bars[i,t-2,j]
            quotes[c] = dict(code=c,day=day,minute=t-2,close=float(prev[3]),
                             reference=float(m.reference[i,j]),volume=float(prev[4]))
        if refill is not None and t==buy:
            from recovery_core import add_budget
            assert not pending and account["budget"] is None
            account["budget"] = add_budget(account["cash"],refill,targets,quotes)
        if extended:
            from paper_core import propose
            account,requests = propose(account,t,m.codes,quotes,age=2,exit_minutes=60,
                                       independent_sales=True,sell_only=True)
            assert all(r[2]==-1 for r in requests)
        elif pending:
            account,requests = unsettled_sell(account,t,m.codes,quotes)
            assert all(r[2]==-1 for r in requests)
        else:
            account,requests = batch(account,t,m.codes,quotes,carry_cap=carry_cap,exposure=exposure,
                                     shortage=shortage,entry_cap=entry_cap)
        assert free_cash(account)>=-1e-5
        for request in requests:
            key,c,side,submit,limit = request
            j = indices[c]
            rule = flat_rule if flat_codes is None or c in flat_codes else "strict"
            if router is not None:
                router.place(t,request,rule,events)
                continue
            fill = match(request,m.bars[i,t,j],m.reference[i,j],m.sell_tax[i],stress,rule)
            queue(events,t,request,fill,delays)
            qty,price,fee = fill
            cash -= side*qty*price+fee
            orders.append((m.days[i],t,c,side,submit,limit,side*qty,price,fee,cash))
    if router is not None:
        orders,cash = router.close(cash)
    assert not events and not active(account) and not account["halt"]
    assert abs(cash-account["cash"])<1e-5
    return account,orders,waiting,skipped


def run(m,stress,policy,plans,output,unsettled_sell=None,extension=None,carry_cap=None,
        flat_rule="strict",flat_codes=None,router=None,limits=None,shortage=None,
        capital=30000,span=None,add_days=None,entry_cap=None):
    if entry_cap is not None:
        assert carry_cap is None and .2<=entry_cap<=1.
    indices = {c:j for j,c in enumerate(m.codes)}
    pos = {}
    assert np.isfinite(capital) and capital>0
    if span is not None:
        begin = m.days.get_loc(span[0])
        end = m.days.get_loc(span[1])
        assert 0<begin<=end and plans.index.equals(m.days[begin:end+1])
    cash = float(capital)
    claims = defaultdict(float)
    unpaid = 0.
    day_rows = []
    orders = []
    goals = {}
    for day,row in plans.iterrows():
        i = m.days.get_loc(day)
        rights = sum(n*m.div[i,indices[c]] for c,n in pos.items())
        claims[i+5] = rights
        paid = claims.pop(i,0.)
        unpaid += rights-paid
        cash += paid
        opening = {c:floor(n*m.split[i,indices[c]]+1e-8) for c,n in pos.items()}
        targets = [c for c in row if c!="cash"]
        goals[day] = {indices[c] for c in targets}
        # On an explicitly scheduled top-up day only the purchases are simulated
        # in the session. All overnight shares stay in the parent account.
        adding = add_days is not None and day in add_days and set(opening)<=set(targets)
        account,book,waiting,skipped = session(m,i,{} if adding else opening,targets,cash,stress,DELAYS[policy],indices,
                                               unsettled_sell,extension,None if adding else carry_cap,flat_rule,flat_codes,router,
                                               1. if limits is None else limits[day],shortage,
                                               refill=opening if adding else None,entry_cap=entry_cap)
        orders.extend(book)
        cash = account["cash"]
        pos = account["positions"]
        if adding:
            assert all(item[3]==1 for item in book)
            pos = pos.copy()
            for c,n in opening.items():
                pos[c] = pos.get(c,0)+n
        missing = len(set(targets)-set(pos))
        stranded = len(set(pos)-set(targets))
        blocked = bool(missing and stranded)
        nav = cash+unpaid+sum(n*m.close[i,indices[c]] for c,n in pos.items())
        day_rows.append((day,cash,unpaid,nav,len(targets),missing,stranded,blocked,waiting,skipped))
    ledger = pd.DataFrame(day_rows,columns="day cash due nav targets missing stranded blocked waiting skipped".split())
    book = pd.DataFrame(orders,columns="date minute code side submit limit qty price fee cash".split())
    path = np.r_[capital,ledger.nav]
    years = (plans.index[-1]-m.days[m.days.get_loc(plans.index[0])-1]).days/365.25
    key = f"{int(stress)}_{policy}"
    out = output/m.pool/key
    out.mkdir(parents=True,exist_ok=True)
    book.to_csv(out/"orders.csv",index=False)
    ledger.to_csv(out/"daily.csv",index=False)
    result = dict(key=key,pool=m.pool,policy=policy,stress=stress,capital=capital,year=2021 if span is None else plans.index[0].year,
                  lag=5,wait=5,age=2,latency=5,attempts=len(book),cagr=(path[-1]/capital)**(1/years)-1,
                  dd=(path/np.maximum.accumulate(path)-1).min(),coverage=1-ledger.missing.sum()/ledger.targets.sum(),
                  stranded=(ledger.stranded>0).sum(),blocked=ledger.blocked.sum(),skipped=ledger.skipped.sum(),
                  waiting=ledger.waiting.sum(),final=path[-1])
    if span is not None:
        result.update(span=span)
    if extension is not None:
        result.update(exit_minutes=60,extend_rotation=extension(["target"]))
    if carry_cap is not None:
        result.update(carry_cap=carry_cap)
    if entry_cap is not None:
        result.update(entry_cap=entry_cap)
    if flat_rule!="strict":
        result.update(flat_rule=flat_rule)
    if flat_codes is not None:
        result.update(flat_codes=sorted(flat_codes))
    weights = verify(m,goals,SimpleNamespace(**result),output,allocate=partial(reserve,buffer=.02),
                     reprice=router.reprice if router is not None else None,limits=limits,shortage=shortage,
                     add_days=add_days,entry_cap=entry_cap)
    if carry_cap is not None or entry_cap is not None or span is not None or add_days is not None:
        result.update(single_peak=weights.max(),over30=int((weights>.30).sum()))
    if span is None and capital==30000 and policy=="base" and extension is None and carry_cap is None and entry_cap is None and flat_rule=="strict" and limits is None:
        source = ROOT/"v128"/m.pool/f"{int(stress)}_buffer"
        for name,df in (("orders",book),("daily",ledger.iloc[:,:8])):
            old = pd.read_csv(source/(name+".csv"),parse_dates=[df.columns[0]],dtype={"code":str})
            pd.testing.assert_frame_equal(df,old,check_dtype=False,rtol=1e-12,atol=1e-7)
    print(m.pool,stress,policy,len(book),flush=True)
    return result
