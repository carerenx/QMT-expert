"""Independent fill ledger and rolling-window checks using the original signal file. See V148.md."""
from math import floor
import numpy as np
import pandas as pd
from main_data import ROOT


def audit_case(m,root,x,signals,compare=True):
    folder = root/str(x.start)/str(x.capital)/x.arm/x.pool/x.key
    ledger = pd.read_csv(folder/"daily.csv",index_col="day")
    fills = pd.read_csv(folder/"fills.csv",dtype={"code":str})
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    stamp = str(x.start)
    first = pd.Timestamp(stamp+"01" if len(stamp)==6 else stamp)
    end = first+pd.DateOffset(months=12)
    dates = m.days[(m.days>=first)&(m.days<end)].strftime("%Y-%m-%d")
    assert ledger.index.equals(dates) and x.first==dates[0] and x.last==dates[-1]
    assert len(fills)==x.executions and len(orders)==x.attempts
    assert not fills.duplicated(["date","code","minute"]).any()
    assert (fills.minute-fills.start).between(0,10).all() and (fills.detail==fills.minute+2).all()
    assert fills.date.is_monotonic_increasing and orders.date.is_monotonic_increasing
    events = signals[signals.day.between(x.first,x.last)].set_index("day")
    assert events.index[0]==x.first_event and len(events)==x.events and orders.date.ge(x.first_event).all()
    if compare and int(x.start)==202101 and x.capital==30000:
        label = x.pool if x.arm=="full" else x.pool+"_"+x.arm
        base = ROOT/"v147/strict/10"/label/x.key
        for name,frame,field in [("daily",ledger.reset_index(),"day"),("fills",fills,"date"),("orders",orders,"date")]:
            old = pd.read_csv(base/(name+".csv"),dtype={"code":str})
            pd.testing.assert_frame_equal(old[old[field]<=x.last],frame,check_exact=False,rtol=0,atol=1e-7)
    trades = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    idx = {c:j for j,c in enumerate(m.codes)}
    cash = x.capital
    low = cash
    pos = {}
    due = {}
    left = 0
    targets = set()
    missed = []
    weights = []
    spans = []
    for row in ledger.itertuples():
        day = row.Index
        if day in events.index:
            assert left==0
            event = events.loc[day]
            targets = set(event.picks.split())
            assert len(targets)==5
            left = 12 if event["mode"]=="dip" else 3
            spans.append(dict(event=day,mode=event["mode"],hold=left,days=0,seen=0))
        i = m.days.get_loc(day)
        due[i+5] = sum(n*m.div[i,idx[c]] for c,n in pos.items())
        cash += due.pop(i,0.)
        pos = {c:floor(n*m.split[i,idx[c]]+1e-8) for c,n in pos.items()}
        available = dict(pos)
        prev = 0
        for t in trades.pop(day,[]):
            assert prev<=t.minute and t.fee>=0
            prev = t.minute
            if t.qty<0:
                available[t.code] += t.qty
                assert available[t.code]>=0 and t.code not in targets
            else:
                assert t.code in targets and t.qty%100==0 and t.qty>0
            pos[t.code] = pos.get(t.code,0)+t.qty
            if not pos[t.code]:
                del pos[t.code]
            cash -= t.qty*t.price+t.fee
            low = min(cash,low)
            assert cash>=-1e-5 and len(pos)<=5
        assert abs(cash-row.cash)<1e-5 and abs(sum(due.values())-row.due)<1e-5
        market = [n*m.close[i,idx[c]] for c,n in pos.items()]
        assert abs(sum(market)+cash+row.due-row.nav)<1e-5
        weights.append(max(market,default=0.)/row.nav)
        assert row.targets==len(targets) and row.missing==len(targets-set(pos))
        assert row.stranded==len(set(pos)-targets)
        if left:
            spans[-1]["days"] += 1
            spans[-1]["seen"] += int(bool(targets & set(pos)))
            left -= 1
            if not left:
                if spans[-1]["seen"]==0:
                    missed.append(spans[-1]["event"])
                targets = set()
    nav = np.r_[x.capital,ledger.nav.to_numpy()]
    assert not trades and abs(fills.fee.sum()-x.fees)<1e-5 and len(pos)==x.at_end
    assert abs(np.min(nav/np.maximum.accumulate(nav)-1)-x.dd)<1e-8
    assert abs(nav[-1]/x.capital-1-x.gain)<1e-9 and abs(max(weights)-x.single_peak)<1e-8
    assert ledger.missing.sum()==x.lost and ledger.missing.gt(0).sum()==x.missing
    assert ledger.missing.eq(5).sum()==x.zero and ledger.missing.eq(4).sum()==x.one
    assert len(missed)==x.empty and (x.empty_days if pd.notna(x.empty_days) else "")==" ".join(missed)
    assert x.truncated==int(left>0) and x.complete+x.truncated==x.events
    return low,spans
