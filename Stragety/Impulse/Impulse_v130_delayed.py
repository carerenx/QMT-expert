# 离线分钟回放 python Stragety/Impulse/Impulse_v130_delayed.py。无交易接口，见 V130.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 前20日成交额中位至少1亿、10点3至90元、涨跌绝对值低于9.3%、有量。
# V128一手预留加2%，先卖后买各20分钟，模拟不同回报时间，存在未结委托则整批等待。
from collections import defaultdict
from functools import partial
from math import floor
from types import SimpleNamespace
import numpy as np
import pandas as pd
from breadth_core import market
from buffered_core import batch
from lot_core import reserve
from main_data import ROOT
from order_guard import active,free_cash,report,start
from validation_core import check_lock
from verify92 import verify

OUT = ROOT/"v130"
DELAYS = dict(base=(1,1),cancel=(1,6),detail=(2,6),long=(2,11))


def match(request,bar,reference,tax,stress):
    key,code,side,submit,limit = request
    high = bar[1]
    low = bar[2]
    if bar[4]<=0 or bar[5]<=0 or (high==low and abs(bar[3]/reference-1)>.045):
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


def session(m,i,opening,targets,cash,stress,delays,indices):
    day = str(m.days[i].date())
    account = start(day,float(cash),opening,targets,stress)
    events = defaultdict(list)
    orders = []
    waiting = 0
    skipped = False
    selling = set(opening)-set(targets)
    buy = (57 if selling else 38)+3*stress
    names = set(opening)|set(targets)
    if set(opening)==set(targets):
        return account,orders,waiting,skipped
    for t in range(37,80+max(delays)):
        for args in events.pop(t,[]):
            report(account,*args)
        if t>=buy+20 or skipped:
            continue
        if active(account):
            waiting += 1
            if t==buy and set(targets)-set(opening):
                skipped = True
            continue
        if t>=buy and selling.intersection(account["positions"]):
            continue
        quotes = {}
        for c in names:
            j = indices[c]
            prev = m.bars[i,t-2,j]
            quotes[c] = dict(code=c,day=day,minute=t-2,close=float(prev[3]),
                             reference=float(m.reference[i,j]),volume=float(prev[4]))
        account,requests = batch(account,t,m.codes,quotes)
        assert free_cash(account)>=-1e-5
        for request in requests:
            key,c,side,submit,limit = request
            j = indices[c]
            fill = match(request,m.bars[i,t,j],m.reference[i,j],m.sell_tax[i],stress)
            queue(events,t,request,fill,delays)
            qty,price,fee = fill
            cash -= side*qty*price+fee
            orders.append((m.days[i],t,c,side,submit,limit,side*qty,price,fee,cash))
    assert not events and not active(account) and not account["halt"]
    assert abs(cash-account["cash"])<1e-5
    return account,orders,waiting,skipped


def run(m,stress,policy,plans):
    indices = {c:j for j,c in enumerate(m.codes)}
    pos = {}
    cash = 30000.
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
        account,book,waiting,skipped = session(m,i,opening,targets,cash,stress,DELAYS[policy],indices)
        orders.extend(book)
        cash = account["cash"]
        pos = account["positions"]
        missing = len(set(targets)-set(pos))
        stranded = len(set(pos)-set(targets))
        blocked = bool(missing and stranded)
        nav = cash+unpaid+sum(n*m.close[i,indices[c]] for c,n in pos.items())
        day_rows.append((day,cash,unpaid,nav,len(targets),missing,stranded,blocked,waiting,skipped))
    ledger = pd.DataFrame(day_rows,columns="day cash due nav targets missing stranded blocked waiting skipped".split())
    book = pd.DataFrame(orders,columns="date minute code side submit limit qty price fee cash".split())
    path = np.r_[30000.,ledger.nav]
    years = (plans.index[-1]-m.days[m.days.get_loc(plans.index[0])-1]).days/365.25
    key = f"{int(stress)}_{policy}"
    out = OUT/m.pool/key
    out.mkdir(parents=True,exist_ok=True)
    book.to_csv(out/"orders.csv",index=False)
    ledger.to_csv(out/"daily.csv",index=False)
    result = dict(key=key,pool=m.pool,policy=policy,stress=stress,capital=30000,year=2021,
                  lag=5,wait=5,age=2,latency=5,attempts=len(book),cagr=(path[-1]/30000.)**(1/years)-1,
                  dd=(path/np.maximum.accumulate(path)-1).min(),coverage=1-ledger.missing.sum()/ledger.targets.sum(),
                  stranded=(ledger.stranded>0).sum(),blocked=ledger.blocked.sum(),skipped=ledger.skipped.sum(),
                  waiting=ledger.waiting.sum(),final=path[-1])
    verify(m,goals,SimpleNamespace(**result),OUT,allocate=partial(reserve,buffer=.02))
    if policy=="base":
        source = ROOT/"v128"/m.pool/f"{int(stress)}_buffer"
        for name,df in (("orders",book),("daily",ledger.iloc[:,:8])):
            old = pd.read_csv(source/(name+".csv"),parse_dates=[df.columns[0]],dtype={"code":str})
            pd.testing.assert_frame_equal(df,old,check_dtype=False,rtol=1e-12,atol=1e-7)
    print(m.pool,stress,policy,len(book),flush=True)
    return result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    results = []
    for label in "ABCDEF":
        data = market(label)
        assert data.days[0]>=pd.Timestamp("2020-01-01") and data.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",dtype=str,index_col=0,parse_dates=True)
        assert len(plans)==1355 and plans.index.equals(data.days[data.days.year>=2021])
        for stress in (True,False):
            for policy in DELAYS:
                results.append(run(data,stress,policy,plans))
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
