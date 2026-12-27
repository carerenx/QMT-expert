"""Alternate 10:00 ETF values, with all execution inputs unchanged. V175.md."""
import numpy as np
import pandas as pd
from observation_core import VERSION,observe
from recovery_core import recovery
from restart_core import window

STEP = .001


def quotes(m):
    dates = m.days.strftime("%Y-%m-%d").tolist()
    amounts = m.amount.to_numpy()
    out = {}
    for i in range(dates.index("2021-01-06"),len(dates)):
        d = dates[i]
        stamp = d+"T10:00:00+08:00"
        prior = dict(codes=m.codes,dates=dates[i-20:i],close=m.close[i-20:i],
                     reference=m.reference[i-20:i],turnover=amounts[i-20:i])
        state = dict(date=dates[i-1],codes=m.codes,version=VERSION,mode="cash",targets=[],remaining=0)
        q = dict(codes=m.codes,complete=True,time=stamp,bar_times=[stamp]*len(m.codes),
                 volume=m.bars[i,30,:,4],reference=m.reference[i])
        original = m.bars[i,30,0,3]
        assert abs(original-round(original,3))<1e-6
        for delta in (0,-1,1):
            price = m.bars[i,30,:,3].astype(float,copy=True)
            if delta:
                price[0] = round(original+STEP*delta,3)
            ans = observe(m.codes,dates[i-20:i+1],prior,state,dict(q,close=price))
            s = ans["state"]
            assert ans["action"]=="evaluate" and len(s["targets"]) in (0,5) and ans["eligible"]>=5
            out[d,delta] = dict(day=d,delta=delta,mode=s["mode"],picks=" ".join(s["targets"]),
                                price=price[0],long_move=ans["long_move"],short_move=ans["short_move"],
                                dip_distance=price[0]*(1-.96/(1+ans["long_move"])),
                                jump_distance=price[0]*(1-1.025/(1+ans["short_move"])))
    return out


def confirmation(m,day,price):
    i = m.days.get_loc(day)
    assert i+2<len(m.days)
    ratios = m.close[i+1:i+3,0]/m.reference[i+1:i+3,0]
    level = float(m.close[i,0]*np.prod(ratios))
    change = m.close[i,0]/price*np.prod(ratios)-1
    return dict(change=change,confirmed=bool(change>1e-12),anchor_distance=price-level)


def signals_for(days,table,delta,only):
    records = []
    choice = []
    rows = []
    remaining = 0
    carry = ["cash"]*5
    for d in days:
        if remaining:
            remaining -= 1
        elif d>="2021-01-06":
            tick = delta if only is None or d==only else 0
            row = table[d,tick]
            choice.append(d)
            carry = row["picks"].split() or ["cash"]*5
            if row["mode"]!="cash":
                remaining = {"dip":11,"jump":2}[row["mode"]]
                records.append(row)
        rows.append(carry.copy())
    return rows,records,choice


def schedule(inputs,table,delta,only=None):
    base = inputs.experiment[0]
    rows,records,choice = signals_for(base.index.strftime("%Y-%m-%d"),table,delta,only)
    plans = pd.DataFrame(rows,index=base.index,columns=base.columns)
    targets,limits,rounds = window(plans,pd.DataFrame(records),base.index[0],base.index[-1]+pd.Timedelta(days=1))
    adds = set()
    checks = []
    for event,record in zip(rounds,records,strict=True):
        day,mode,i,n,hold = event
        assert day==record["day"] and mode==record["mode"]
        if mode=="dip" and n>=3:
            decision = confirmation(inputs.market,day,record["price"])
            if decision["confirmed"] and n>=4:
                adds.add(targets.index[i+3])
                for later in targets.index[i+3:i+n]:
                    limits[later] = 1.
            checks.append(dict(day=day,**decision))
    if delta==0:
        pd.testing.assert_frame_equal(targets,base)
        assert rounds==inputs.experiment[2] and limits==inputs.experiment[1] and adds==inputs.adds
    return (targets,limits,rounds),adds,checks,choice


def guardrails(inputs,table,dates):
    rows = []
    for d in dates:
        ref = table[d,0]
        for sign in (-1,1):
            test = table[d,sign]
            flip = False
            distance = None
            if ref["mode"]=="dip":
                first = confirmation(inputs.market,d,ref["price"])
                other = confirmation(inputs.market,d,test["price"])
                assert abs(first["change"]-recovery(inputs.market,d))<1e-12
                flip = first["confirmed"]!=other["confirmed"]
                distance = first["anchor_distance"]
            rows.append(dict(day=d,price=ref["price"],delta=sign,original=ref["mode"],other=test["mode"],
                             change=ref["mode"]!=test["mode"],flip=flip,anchor_distance=distance,
                             dip_distance=ref["dip_distance"],jump_distance=ref["jump_distance"]))
    return pd.DataFrame(rows)
