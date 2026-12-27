"""Independent evaluation at the beginning of a new account. V178.md."""
import numpy as np
import pandas as pd
from capital_core import folder
from intraday_risk_core import account_window,drawdown
from observation_core import VERSION,observe
from omission_core import CASH
from recovery_core import recovery
from restart_core import window,case


def opportunities(m):
    dates = m.days.strftime("%Y-%m-%d").tolist()
    amount = m.amount.to_numpy()
    candidates = {}
    for i in range(dates.index("2021-01-04"),len(dates)):
        day = dates[i]
        stamp = day+"T10:00:00+08:00"
        state = dict(date=dates[i-1],codes=m.codes,version=VERSION,mode="cash",targets=[],remaining=0)
        prior = dict(dates=dates[i-20:i],codes=m.codes,close=m.close[i-20:i],
                     reference=m.reference[i-20:i],turnover=amount[i-20:i])
        snapshot = dict(codes=m.codes,complete=True,time=stamp,bar_times=[stamp]*len(m.codes),
                        close=m.bars[i,30,:,3],reference=m.reference[i],volume=m.bars[i,30,:,4])
        response = observe(m.codes,dates[i-20:i+1],prior,state,snapshot)
        assert response["action"]=="evaluate"
        current = response["state"]
        assert len(current["targets"]) in (0,5)
        if current["targets"]:
            candidates[day] = dict(day=day,mode=current["mode"],picks=" ".join(current["targets"]),
                                   qualified=response["eligible"],short=response["short_move"],long=response["long_move"])
    return candidates


def launch(dates,allowed,earliest):
    assert dates.is_monotonic_increasing and dates.is_unique and dates[0]<=earliest<=dates[-1]
    cursor = int(dates.searchsorted(earliest))
    plans = pd.DataFrame("cash",index=dates,columns=range(5),dtype=object)
    records = []
    while cursor<len(dates):
        day = dates[cursor].strftime("%Y-%m-%d")
        event = allowed.get(day)
        if event is None:
            cursor += 1
            continue
        assert event["day"]==day and len(set(event["picks"].split()))==5
        n = {"jump":3,"dip":12}[event["mode"]]
        plans.iloc[cursor:cursor+n] = [event["picks"].split()]*min(n,len(dates)-cursor)
        records.append(event)
        cursor += n
    assert records
    return plans,pd.DataFrame(records)


def confirmed(m,plans,signals):
    selected,limits,rounds = window(plans,signals,plans.index[0],plans.index[-1]+pd.Timedelta(days=1))
    adds = set()
    for day,mode,i,n,hold in rounds:
        if mode=="dip" and n>=4 and recovery(m,day)>1e-12:
            adds.add(selected.index[i+3])
            for d in selected.index[i+3:i+n]:
                limits[d] = 1.
    return (selected,limits,rounds),adds


def changes(original,variant):
    plans = original[0]
    other = variant[0]
    assert plans.index.equals(other.index)
    different = (plans.to_numpy()!=other.to_numpy()).any(axis=1)
    dates = plans.index[different]
    events = {item[:2] for item in original[2]}
    changed = {item[:2] for item in variant[2]}
    return dict(days=len(dates),first_difference=str(dates[0].date()) if len(dates) else "",
                last_difference=str(dates[-1].date()) if len(dates) else "",
                drop=len(events-changed),new=len(changed-events))


def exercise(inputs,experiment,adds,root,name,rule):
    m = inputs.market
    row = case(m,experiment,root/rule,name,CASH,"confirmed",add_days=adds,entry_cap=.25,flat_rule=rule)
    dest = folder(root/rule,name,CASH,m.pool,row["key"])
    targets = experiment[0].copy()
    dates = targets.index
    idx = inputs.experiment[0].index.get_indexer(dates)
    assert (idx>=0).all()
    grid = inputs.grid[idx]
    targets.index = dates.strftime("%Y-%m-%d")
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,grid,dest,targets,CASH)
    nav = np.r_[CASH,arrays["nav"]]
    peak,trough,_,dd = drawdown(nav)
    weights = arrays["largest"]/arrays["nav"]
    assert abs(nav[-1]-row["final"])<1e-5 and dd>=-row["dd"]-1e-9
    assert abs(weights[240::241].max()-row["single_peak"])<1e-8
    row.update(flat_rule=rule,minute_dd=dd,peak=weights.max(),adds=len(adds),
               dip=sum(r[1]=="dip" for r in experiment[2]))
    assert ledger.day.tolist()==targets.index.tolist()
    return row,dest,ledger.set_index("day").close
