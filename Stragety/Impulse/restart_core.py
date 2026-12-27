"""Independent restarts on the frozen signal calendar. See V148.md."""
from pathlib import Path
import pandas as pd
from delayed_core import run
from rematch_core import Router
from exit_core import separate
from shortage_core import Shortage


def window(plans,signals,begin,end):
    assert plans.index.is_unique and plans.index.is_monotonic_increasing and begin<end
    dates = plans.index[(plans.index>=begin)&(plans.index<end)]
    assert len(dates)>0 and end<=plans.index[-1]+pd.Timedelta(days=1)
    choices = signals[signals.day.isin(dates.strftime("%Y-%m-%d"))]
    assert choices.day.is_unique and choices.day.is_monotonic_increasing and len(choices)>0
    first = pd.Timestamp(choices.day.iloc[0])
    targets = plans.loc[dates].copy()
    targets.loc[dates<first] = "cash"
    limits = dict.fromkeys(dates,1.)
    rounds = []
    for row in choices.itertuples():
        t = dates.get_loc(row.day)
        hold = {"dip":12,"jump":3}[row.mode]
        sessions = dates[t:t+hold]
        assert targets.loc[sessions].values.tolist()==[row.picks.split()]*len(sessions)
        if row.mode=="dip":
            for d in sessions:
                limits[d] = .5
        rounds.append((row.day,row.mode,t,len(sessions),hold))
    assert targets.ne("cash").any(axis=1).sum()==sum(v[3] for v in rounds)
    return targets,limits,rounds


def empty_events(daily,rounds):
    absent = []
    complete = 0
    for day,mode,i,n,hold in rounds:
        group = daily.iloc[i:i+n]
        assert len(group)==n and group.targets.eq(5).all()
        if n==hold:
            complete += 1
            if group.missing.eq(5).all():
                absent.append(day)
    return complete,absent


def case(m,experiment,root,start,capital,arm,stress=True,allocate=Shortage,add_days=None,
         carry_cap=None,entry_cap=None,flat_rule="strict",flat_codes=None):
    assert flat_rule in ("strict","sell")
    if flat_codes is not None:
        assert flat_rule=="sell" and set(flat_codes)<=set(m.codes[1:])
    if arm in ("confirmed","fixed"):
        assert isinstance(add_days,set) and add_days<=set(experiment[0].index)
    else:
        assert arm in ("full","half","lots") and add_days is None
    plans,limits,rounds = experiment
    router = Router(10,early=True)
    allocator = allocate(m.codes,plans) if arm=="lots" else None
    out = Path(root)/start/str(capital)/arm
    span = (plans.index[0],plans.index[-1])
    row = run(m,stress,"long",plans,out,separate,lambda names:not names,flat_rule=flat_rule,router=router,
              limits=None if arm=="full" else limits,shortage=allocator,capital=capital,span=span,add_days=add_days,
              carry_cap=carry_cap,entry_cap=entry_cap,flat_codes=flat_codes)
    assert not router.audit
    path = out/m.pool/row["key"]
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    fills = pd.DataFrame(router.trades,columns="date code start minute qty price fee detail".split())
    fills.to_csv(path/"fills.csv",index=False)
    if allocator is not None and allocate is not Shortage:
        fields = "day code held slot required original assigned".split()
        pd.DataFrame(allocator.log,columns=fields).to_csv(path/"budget.csv",index=False)
    complete,absent = empty_events(daily,rounds)
    if len(fills):
        assert fills.date.min()>=pd.Timestamp(rounds[0][0])
    row.pop("span")
    row.update(start=start,first=span[0],last=span[1],first_event=rounds[0][0],arm=arm,
               gain=row["final"]/capital-1,events=len(rounds),complete=complete,truncated=len(rounds)-complete,
               empty=len(absent),empty_days=" ".join(absent),zero=int(daily.missing.eq(5).sum()),
               one=int(daily.missing.eq(4).sum()),missing=int(daily.missing.gt(0).sum()),
               lost=int(daily.missing.sum()),target_days=int(daily.targets.sum()),
               fees=float(fills.fee.sum()),executions=len(fills),turnover=float((fills.qty.abs()*fills.price).sum()),
               at_end=int(daily.targets.iloc[-1]-daily.missing.iloc[-1]+daily.stranded.iloc[-1]),
               shortages=len(allocator.budgets) if allocator else 0)
    return row
