"""Calendar starts sharing the same first event. See V180.md."""
from bisect import bisect_left
import numpy as np
import pandas as pd
from capital_core import folder
from intraday_risk_core import account_window
from omission_core import CASH
from restart_core import case
from restart_signal_core import launch,confirmed


def cutoffs(index):
    assert index.is_monotonic_increasing and index.is_unique
    for day in index:
        exclusive = day+pd.DateOffset(years=1)
        if exclusive>index[-1]+pd.Timedelta(days=1):
            break
        end = index[index.searchsorted(exclusive)-1]
        yield str(day.date()),str(end.date())


def schedules(index,original,candidates):
    baseline = sorted(original)
    possible = sorted(candidates)
    assert set(baseline)<=set(possible)
    result = []
    for first,last in cutoffs(index):
        early = possible[bisect_left(possible,first)]
        wait = baseline[bisect_left(baseline,first)]
        assert first<=early<=wait<=last
        result.append(dict(first=first,last=last,wait=wait,reset=early,
                           advance=index.get_loc(wait)-index.get_loc(early),branch=candidates[early]["mode"]))
    return pd.DataFrame(result)


def minute_prefix(values,capital):
    assert len(values)>0 and len(values)%241==0 and np.isfinite(values).all() and values.min()>0
    maximum = np.maximum.accumulate(np.r_[capital,values])[1:]
    return np.maximum.accumulate(1-values/maximum)[240::241]


def path_to(inputs,available,day,end,root,rule):
    m = inputs.market
    dates = inputs.experiment[0].loc[day:end].index
    plans,events = launch(dates,available,dates[0])
    experiment,adds = confirmed(m,plans,events)
    row = case(m,experiment,root/rule,day,CASH,"confirmed",add_days=adds,entry_cap=.25,flat_rule=rule)
    path = folder(root/rule,day,CASH,m.pool,row["key"])
    idx = inputs.experiment[0].index.get_indexer(dates)
    assert min(idx)>=0 and events.day.iloc[0]==day
    targets = plans.copy()
    targets.index = dates.strftime("%Y-%m-%d")
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,inputs.grid[idx],path,targets,CASH)
    assert ledger.day.tolist()==targets.index.tolist()
    daily = pd.read_csv(path/"daily.csv",index_col="day")
    assert daily.index.equals(targets.index)
    gains = arrays["nav"][240::241]/CASH-1
    risk = minute_prefix(arrays["nav"],CASH)
    assert abs(gains[-1]-row["gain"])<1e-9 and risk[-1]>=-row["dd"]-1e-8
    table = pd.DataFrame(dict(gain=gains,dd=risk,events=targets.index.isin(events.day).cumsum(),
                              adds=dates.isin(adds).cumsum(),lost=daily.missing.cumsum()),index=daily.index)
    for file,metric in (("orders","orders"),("fills","fills")):
        df = pd.read_csv(path/(file+".csv"))
        table[metric] = df.groupby("date").size().reindex(table.index,fill_value=0).cumsum()
        if file=="fills":
            table["fees"] = df.groupby("date").fee.sum().reindex(table.index,fill_value=0).cumsum()
    assert abs(table.fees.iloc[-1]-row["fees"])<1e-6
    assert table.orders.iloc[-1]==row["attempts"] and table.fills.iloc[-1]==row["executions"]
    table.to_csv(path/"prefix.csv")
    return table


def compare_slice(long_path,reference,first,last):
    for file in ("orders.csv","fills.csv","daily.csv"):
        full = pd.read_csv(long_path/file,dtype={"code":str})
        old = pd.read_csv(reference/file,dtype={"code":str})
        initial = old[old.iloc[:,0]<first]
        if file=="daily.csv":
            assert initial.nav.eq(CASH).all() and initial.cash.eq(CASH).all()
            assert initial.targets.eq(0).all() and old.day.iloc[-1]==last
        else:
            assert initial.empty
        sliced = full.loc[full.iloc[:,0]<=last].reset_index(drop=True)
        expected = old.loc[old.iloc[:,0]>=first].reset_index(drop=True)
        pd.testing.assert_frame_equal(sliced,expected,check_dtype=False,rtol=0,atol=1e-7)
