# 离线核验：python Stragety/Impulse/verify92.py。先运行Impulse_v92_wallet.py，见V92.md。
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock

OUT = ROOT/"v92"


def verify(m,targets,x,root=OUT,allocate=None,frames=None,entry_cap=None,reprice=None,limits=None,shortage=None,
           add_days=None):
    if frames is None:
        folder = root/m.pool/x.key
        orders = pd.read_csv(folder/"orders.csv",dtype={"code":str},parse_dates=["date"])
        daily = pd.read_csv(folder/"daily.csv",index_col=0,parse_dates=True)
    else:
        orders = frames[0]
        daily = frames[1].set_index("day")
    weights = []
    assert orders.date.is_monotonic_increasing
    assert not orders.duplicated(["date","code","minute"]).any()
    assert len(orders)==x.attempts
    start = m.days.searchsorted(str(x.year))
    stop = len(m.days)
    if getattr(x,"span",None) is not None:
        start = m.days.get_loc(x.span[0])
        stop = m.days.get_loc(x.span[1])+1
        assert 0<start<stop<=len(m.days)
    assert daily.index.equals(m.days[start:stop]) and orders.date.isin(daily.index).all()
    groups = {d:list(g.itertuples()) for d,g in orders.groupby("date")}
    capital = float(x.capital)
    positions = np.zeros(len(m.codes),dtype=int)
    payments = {}
    peak = capital
    dd = 0.
    stress = int(x.stress)
    rate = .01 if stress else .02
    indices = {code:j for j,code in enumerate(m.codes)}
    for info in daily.itertuples():
        date = info.Index
        i = m.days.get_loc(date)
        payments[i+x.lag] = float(sum(positions[j]*m.div[i,j] for j in np.flatnonzero(positions)))
        capital += payments.pop(i,0.)
        positions = (positions*m.split[i]+1e-8).astype(int)
        opening = set(np.flatnonzero(positions))
        wanted = targets[date]
        rejected = opening-wanted
        earliest = {}
        budgets = {}
        adding = add_days is not None and date in add_days and not rejected
        if adding:
            assert len(wanted)==5 and limits[date]==1. and shortage is None
            snapshot = 33+x.latency+3*stress-x.age
            names = sorted(wanted)
            value = positions[names]*m.bars[i,snapshot,names,3]
            gap = np.maximum((capital+value.sum())/5-value,0.)
            if gap.sum()>capital:
                gap *= capital/gap.sum()
            budgets = dict(zip(names,gap))
            assert sum(budgets.values())<=capital+1e-6
        previous = -1
        for a in groups.get(date,[]):
            j = indices[a.code]
            t = a.minute
            assert j>0 and previous<=t and t>=earliest.get(j,0)
            previous = t
            assert 0<=abs(a.qty)<=a.submit and a.side in (-1,1) and a.side*a.qty>=0
            earliest[j] = t+1+(x.wait if abs(a.qty)<a.submit else 0)
            prev = m.bars[i,t-getattr(x,"age",1),j]
            bar = m.bars[i,t,j]
            ref = m.reference[i,j]
            assert a.submit<=prev[4]*rate
            if reprice is None:
                assert abs(a.qty)<=bar[4]*rate
            else:
                px = reprice(m,i,j,a,x)
            if a.side>0:
                assert j in wanted and (adding or j not in opening) and not any(positions[k] for k in rejected)
                if not budgets:
                    available = capital
                    if limits is not None:
                        ratio = limits[date]
                        assert 0<=ratio<=1
                        snap = (52 if rejected else 33)+x.latency+3*stress-x.age
                        held = sum(positions[k]*m.bars[i,snap,k,3] for k in opening & wanted)
                        available = max(0.,capital*ratio-held*(1-ratio))
                    slot = available/(5-len(opening & wanted))
                    budgets = dict.fromkeys(wanted-opening,slot)
                    if allocate is not None:
                        snapshot = (52 if rejected else 33)+x.latency+3*stress-x.age
                        budgets = allocate(sorted(budgets),slot,m.bars[i,snapshot],m.reference[i],stress)
                        if shortage is not None and limits[date]<1:
                            budgets = shortage.validate(date,slot,m.bars[i,snapshot],m.reference[i],stress,budgets)
                        assert sum(budgets.values())<=available+1e-6
                    cap = getattr(x,"carry_cap",entry_cap) if opening & wanted else entry_cap
                    if cap is not None:
                        mark_time = (52 if rejected else 33)+x.latency+3*stress-x.age
                        value = capital+sum(positions[k]*m.bars[i,mark_time,k,3] for k in opening & wanted)
                        for k in budgets:
                            budgets[k] = min(budgets[k],cap*value)
                baseline = 52 if rejected else 33
                limit = np.floor(min(ref*1.095,prev[3]*1.01)*100+1e-8)/100
                assert a.submit%100==0 and a.qty%100==0
                need = limit*a.submit
                assert need*(1.00052+.001*stress)+max(5,.0003*need)<=budgets[j]+1e-5
            else:
                assert j in rejected and positions[j]>=a.submit
                assert a.submit%100==0 or a.submit==positions[j]
                assert a.qty%100==0 or -a.qty==positions[j]
                baseline = 32
                limit = np.ceil(max(ref*.905,prev[3]*.99)*100-1e-8)/100
            baseline += getattr(x,"latency",0)
            duration = getattr(x,"exit_minutes",20) if a.side<0 and (not wanted or getattr(x,"extend_rotation",False)) else 20
            assert baseline+3*stress<=t<baseline+3*stress+duration and abs(limit-a.limit)<1e-6
            if a.qty and reprice is None:
                assert bar[5]>0
                if bar[1]==bar[2] and abs(bar[3]/ref-1)>.045:
                    rule = getattr(x,"flat_rule","strict")
                    assert not hasattr(x,"flat_codes") or a.code in x.flat_codes
                    if a.side<0:
                        assert rule in ("sell","both") and bar[3]>ref
                    else:
                        assert rule=="both" and bar[3]<ref
                avg = bar[5]/bar[4]
                assert bar[2]-.011<=avg<=bar[1]+.011
                px = bar[1 if a.qty>0 else 2] if stress else min(bar[1],max(bar[2],avg))
            if a.qty:
                assert abs(px-a.price)<1e-7 and (a.price-limit)*a.side<=1e-8
                gross = abs(a.qty)*px
                tax = (.001 if date<pd.Timestamp("2023-08-28") else .0005) if a.qty<0 else 0.
                fee = max(5,.0003*gross)+gross*(.00052+tax+.001*stress)
                assert abs(a.fee-fee)<1e-6
                capital -= a.qty*px+fee
                positions[j] += a.qty
                if a.qty>0:
                    budgets[j] -= gross+fee
                    assert budgets[j]>=-1e-5
            else:
                assert a.price==0 and a.fee==0
            assert abs(capital-a.cash)<1e-5 and capital>=-1e-5
        actual = set(np.flatnonzero(positions))
        assert len(actual)<=5 and len(wanted-actual)==info.missing and len(actual-wanted)==info.stranded
        assert bool((actual-wanted) and (wanted-actual))==info.blocked
        assert abs(sum(payments.values())-info.due)<1e-5 and abs(info.cash-capital)<1e-5
        nav = capital+sum(payments.values())+positions@m.close[i]
        assert abs(nav-info.nav)<1e-5
        weights.append(float(max(positions*m.close[i])/nav))
        peak = max(peak,nav)
        dd = min(dd,nav/peak-1)
    years = (m.days[stop-1]-m.days[start-1]).days/365.25
    assert abs((nav/x.capital)**(1/years)-1-x.cagr)<1e-9 and abs(dd-x.dd)<1e-9
    assert abs(1-daily.missing.sum()/daily.targets.sum()-x.coverage)<1e-10
    return np.array(weights)


if __name__=="__main__":
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    r = pd.read_csv(OUT/"results.csv")
    assert len(r)==132 and not r.duplicated(["pool","key"]).any()
    for label in "EFABCD":
        m = market(label)
        frame = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        targets = {day:{m.codes.index(c) for c in row if c!="cash"} for day,row in zip(frame.index,frame.values)}
        g = r[r.pool==label]
        assert len(g)==22
        for x in g.itertuples():
            verify(m,targets,x)
        print(label,len(g),int(g.attempts.sum()),flush=True)
        del m
