"""Frozen V81 event labels and validation of each 10:00 target. No account access."""
import pandas as pd
from main_data import ROOT
from observation_core import VERSION,observe


def schedule(m):
    dates = m.days.strftime("%Y-%m-%d").tolist()
    assert dates[0]>="2020-01-01" and dates[-1]=="2026-08-06"
    assert m.days.is_unique and m.days.is_monotonic_increasing
    plans = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,dtype=str)
    assert len(plans)==1355 and list(plans.index)==[d for d in dates if d>="2021"]
    state = dict(date=dates[20],codes=m.codes,version=VERSION,mode="cash",targets=[],remaining=0)
    amount = m.amount.to_numpy()
    labels = {}
    event = None
    for i in range(21,len(dates)):
        d = dates[i]
        prior = dict(codes=m.codes,dates=dates[i-20:i],close=m.close[i-20:i],
                     reference=m.reference[i-20:i],turnover=amount[i-20:i])
        stamp = d+"T10:00:00+08:00"
        quote = dict(codes=m.codes,complete=True,time=stamp,bar_times=[stamp]*len(m.codes),
                     close=m.bars[i,30,:,3],volume=m.bars[i,30,:,4],reference=m.reference[i])
        obs = observe(m.codes,dates[i-20:i+1],prior,state,quote)
        state = obs["state"]
        if obs["action"]=="evaluate":
            event = d if state["targets"] else None
        if d<"2021":
            continue
        assert state["targets"]==[c for c in plans.loc[d] if c!="cash"]
        assert bool(event)==bool(state["targets"])
        labels[d] = dict(event=event,mode=state["mode"],left=state["remaining"],
                         targets=tuple(state["targets"]))
    return labels
