"""Minute account simulator shared by V92 and V100. See V92.md."""
import numpy as np
import pandas as pd


def replay(m,plan,capital,stress,wait,lag,year=2021,freeze=frozenset(),latency=0,age=1,exit_minutes=20,allocate=None,entry_cap=None):
    start = m.days.searchsorted(str(year))
    cash = float(capital)
    due = np.zeros(len(m.days)+lag)
    unpaid = 0.
    pos = np.zeros(len(m.codes),dtype=int)
    orders = []
    daily = []
    rate = .01 if stress else .02
    assert type(latency) is int and 0<=latency<=30
    assert type(age) is int and age in (1,2,3) and (age==1 or latency>=5)
    assert exit_minutes==20 or (exit_minutes==60 and latency==5)
    delay = latency+(3 if stress else 0)
    for i in range(start,len(m.days)):
        rights = pos@m.div[i]
        due[i+lag] += rights
        unpaid += rights-due[i]
        cash += due[i]
        pos = np.floor(pos*m.split[i]+1e-8).astype(int)
        overnight = pos.copy()
        wanted = set(plan[i]) - {-1}
        assert 0 not in wanted and len(wanted)<=5
        sales = set(np.flatnonzero(pos))-wanted
        blocked = False
        for side in (-1,1):
            if side>0 and any(pos[j] for j in sales):
                blocked = bool(wanted-set(np.flatnonzero(pos)))
                break
            if side>0 and m.days[i] in freeze:
                break
            names = sorted(sales if side<0 else wanted-set(np.flatnonzero(pos)))
            if not names:
                continue
            begin = 30+delay+(2 if side<0 else (22 if sales else 3))
            tax = m.sell_tax[i] if side<0 else 0
            costs = .00052+tax+(.001 if stress else 0.)
            slot = cash/max(1,5-np.count_nonzero(pos))
            budget = dict.fromkeys(names,slot)
            if side>0 and allocate is not None:
                budget = allocate(names,slot,m.bars[i,begin-age],m.reference[i],stress)
                assert set(budget)==set(names) and min(budget.values())>=0 and sum(budget.values())<=cash+1e-6
            if side>0 and entry_cap is not None:
                assert 0<entry_cap<=1
                mark = cash+pos@m.bars[i,begin-age,:,3]
                budget = {j:min(x,mark*entry_cap) for j,x in budget.items()}
            ready = dict.fromkeys(names,begin)
            duration = exit_minutes if side<0 and not wanted else 20
            for t in range(begin,begin+duration):
                for j in names:
                    if t<ready[j] or (side<0 and not pos[j]):
                        continue
                    prev = m.bars[i,t-age,j]
                    ref = m.reference[i,j]
                    if prev[4]<=0:
                        continue
                    if side>0:
                        assert not overnight[j]
                        limit = np.floor(min(ref*1.095,prev[3]*1.01)*100+1e-8)/100
                        affordable = min(budget[j]/(1+costs+.0003),(budget[j]-5)/(1+costs))
                        need = int(affordable/limit/100)*100
                        if need<=0:
                            ready[j] = begin+20
                            continue
                    else:
                        limit = np.ceil(max(ref*.905,prev[3]*.99)*100-1e-8)/100
                        need = pos[j]
                    cap = int(prev[4]*rate)
                    sent = need if cap>=need else cap//100*100
                    if not sent:
                        continue
                    if side>0:
                        reserved = sent*limit
                        assert reserved*(1+costs)+max(5,reserved*.0003)<=budget[j]+1e-6
                    bar = m.bars[i,t,j]
                    qty = 0
                    price = 0.
                    fee = 0.
                    if bar[4]>0 and bar[5]>0 and not (bar[1]==bar[2] and abs(bar[3]/ref-1)>.045):
                        avg = bar[5]/bar[4]
                        if bar[2]-.011<=avg<=bar[1]+.011:
                            px = bar[1 if side>0 else 2] if stress else np.clip(avg,bar[2],bar[1])
                            if side*(px-limit)<=1e-9:
                                can = int(bar[4]*rate)
                                qty = sent if sent<=can else can//100*100
                                if qty:
                                    price = px
                                    value = price*qty
                                    fee = max(5.,.0003*value)+costs*value
                                    cash -= side*value+fee
                                    budget[j] -= side*value+fee
                                    pos[j] += side*qty
                                    assert min(cash,budget[j],pos[j])>=-1e-5
                    if qty<sent:
                        ready[j] = t+wait+1
                    orders.append((m.days[i],t,m.codes[j],side,sent,limit,side*qty,price,fee,cash))
        actual = set(np.flatnonzero(pos))
        assert len(actual)<=5 and unpaid>=-1e-6
        daily.append((m.days[i],cash,unpaid,cash+unpaid+pos@m.close[i],len(wanted),len(wanted-actual),
                      len(actual-wanted),blocked))
    book = pd.DataFrame(orders,columns="date minute code side submit limit qty price fee cash".split())
    frame = pd.DataFrame(daily,columns="day cash due nav targets missing stranded blocked".split())
    path = np.r_[capital,frame.nav]
    years = (m.days[-1]-m.days[start-1]).days/365.25
    result = dict(pool=m.pool,capital=capital,stress=stress,wait=wait,lag=lag,year=year,
                  cagr=(path[-1]/capital)**(1/years)-1,dd=(path/np.maximum.accumulate(path)-1).min(),
                  coverage=1-frame.missing.sum()/frame.targets.sum(),blocked=frame.blocked.sum(),
                  stranded=frame.stranded.gt(0).sum(),partial=((book.qty!=0)&(book.qty.abs()<book.submit)).sum(),
                  empty=(book.qty==0).sum(),attempts=len(book),fees=book.fee.sum(),final=path[-1])
    return result,book,frame
