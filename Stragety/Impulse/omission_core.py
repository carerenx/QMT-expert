"""Historical stock omissions on the unmodified signal schedule. See V170.md."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from capital_core import BASE,sample,folder,compare
from fixed_pool_core import decisions
from intraday_risk_core import account_window,drawdown
from main_data import ROOT,times
from rank_control_core import orders
from restart_core import case
from selection_core import calendar,market_cache,assemble_pool
from validation_core import check_lock

CASH = 50000
REFERENCES = {"strict":ROOT/"v168","sell":ROOT/"v169"}


@dataclass
class Inputs:
    market: object
    cache: dict
    marks: dict
    grid: np.ndarray
    experiment: tuple
    adds: set
    ranking: dict


def load(pool,output):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    dest = output/"checks"/pool
    dest.mkdir(exist_ok=True,parents=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(members),dest,marks)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}==set(marks)
    m = assemble_pool(pool,members,cache,days)
    plans,signals = decisions(m)
    experiment,_,adds = sample(m,plans,signals,"20210104","continuous")
    grid = times(calendar())[-len(plans)*241:].to_numpy().reshape(-1,241)
    ranking = orders(m,signals)
    assert len(adds)==11 and len(ranking)==60
    for reference in REFERENCES.values():
        table = pd.read_csv(reference/"checks"/pool/"orders.csv",index_col="day")
        assert list(ranking)==table.index.tolist() and list(ranking.values())==table.order.str.split().tolist()
    return Inputs(m,cache,marks,grid,experiment,adds,ranking)


def exclude(experiment,ranking,absent):
    original,limits,rounds = experiment
    plans = original.copy()
    changes = []
    for day,mode,i,n,hold in rounds:
        order = ranking[day]
        assert original.iloc[i:i+n].values.tolist()==[order[:5]]*n
        remaining = [c for c in order if c not in absent]
        assert len(remaining)>=5 and len(set(remaining))==len(remaining)
        names = remaining[:5]
        drops = [c for c in order[:5] if c in absent]
        new = [c for c in names if c not in order[:5]]
        assert len(drops)==len(new)
        if drops:
            plans.iloc[i:i+n] = [names]*n
            changes.append(dict(day=day,mode=mode,removed=" ".join(drops),replacement=" ".join(new),
                                picks=" ".join(names),days=n))
    assert not plans.isin(list(absent)).any().any()
    assert plans.eq("cash").equals(original.eq("cash"))
    return (plans,limits,rounds),changes


def simulate(inputs,variant,root,name,rule):
    m = inputs.market
    row = case(m,variant,root/rule,name,CASH,"confirmed",add_days=inputs.adds,
               entry_cap=.25,flat_rule=rule)
    dest = folder(root/rule,name,CASH,m.pool,row["key"])
    targets = variant[0].copy()
    targets.index = targets.index.strftime("%Y-%m-%d")
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,inputs.grid,dest,targets,CASH)
    nav = np.r_[CASH,arrays["nav"]]
    peak,trough,_,dd = drawdown(nav)
    assert abs(nav[-1]-row["final"])<1e-5 and dd>=-row["dd"]-1e-9
    weights = arrays["largest"]/arrays["nav"]
    assert abs(weights[240::241].max()-row["single_peak"])<1e-8
    cut = int((variant[0].index.year<=2023).sum())
    mid = ledger.close.iloc[cut-1]
    def stamp(j):
        return str(pd.Timestamp(inputs.grid.ravel()[j-1])) if j else "initial"
    row.update(flat_rule=rule,minute_dd=dd,dd_start=stamp(peak),dd_end=stamp(trough),
               peak=weights.max(),before=mid/CASH-1,after=nav[-1]/mid-1)
    if name=="original":
        compare(dest,folder(REFERENCES[rule],name,CASH,m.pool,row["key"]))
    return row


def prefix(path,base,first,excluded):
    for f,table in base.items():
        df = pd.read_csv(path/f,dtype={"code":str})
        if "code" in df:
            assert not df.code.isin(list(excluded)).any()
        def before(frame):
            return frame[frame.iloc[:,0]<first]
        pd.testing.assert_frame_equal(before(df),before(table),check_dtype=False,rtol=0,atol=1e-7)
