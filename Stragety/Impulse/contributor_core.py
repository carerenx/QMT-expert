"""Contribution ranking from closed historical ledgers only. See V172.md."""
from collections import Counter
from dataclasses import replace
import numpy as np
import pandas as pd
from capital_core import folder
from fixed_pool_core import decisions
from main_data import ROOT
from omission_core import CASH
from recovery_core import recovery
from restart_core import window

CUT = pd.Timestamp("2024-01-01")


def closing(path,dates):
    assert len(dates) and dates.max()<CUT
    frame = pd.read_csv(path/"daily.csv",usecols=["day","nav"],nrows=len(dates))
    assert frame.day.tolist()==dates.strftime("%Y-%m-%d").tolist()
    final = float(frame.nav.iloc[-1])
    assert np.isfinite(final) and final>0
    return final


def selection(frame):
    eligible = frame[frame.early_count>0]
    assert eligible.code.is_unique and len(eligible)>=10
    assert np.isfinite(eligible.score).all()
    def edge(increasing):
        return eligible.sort_values(["score","code"],ascending=[increasing,True]).code.iloc[:5].tolist()
    result = {"high":edge(False),"low":edge(True)}
    assert not set(result["high"])&set(result["low"])
    return result


def training(inputs,rule):
    pool = inputs.market.pool
    past = inputs.experiment[0].index
    past = past[past<CUT]
    assert past[-1]==pd.Timestamp("2023-12-29")
    counts = Counter(c for d,v in inputs.ranking.items() if pd.Timestamp(d)<CUT for c in v[:5])
    def value(name):
        return closing(folder(ROOT/"v170"/rule,name,CASH,pool,"1_long"),past)
    base = value("original")
    rows = []
    for code in inputs.market.codes[1:]:
        without = value(code) if counts[code] else base
        rows.append(dict(pool=pool,flat_rule=rule,code=code,early_count=counts[code],
                         early_base=base,early_without=without,score=base/without-1))
    return pd.DataFrame(rows)


def fresh(inputs):
    m = inputs.market
    plans,signals = decisions(m)
    experiment = window(plans,signals,CUT,plans.index[-1]+pd.Timedelta(days=1))
    targets,limits,rounds = experiment
    adds = set()
    for day,mode,i,n,hold in rounds:
        if mode=="dip" and n>=4 and recovery(m,day)>1e-12:
            adds.add(targets.index[i+3])
            for d in targets.index[i+3:i+n]:
                limits[d] = 1.
    start = rounds[0][2]
    assert targets.iloc[:start].eq("cash").all().all()
    assert targets.iloc[start:].equals(inputs.experiment[0].loc[targets.index[start:]])
    assert adds=={d for d in inputs.adds if d>=targets.index[start]}
    ranking = {d:v for d,v in inputs.ranking.items() if pd.Timestamp(d)>=CUT}
    assert list(ranking)==[r[0] for r in rounds]
    return replace(inputs,experiment=experiment,ranking=ranking,adds=adds,grid=inputs.grid[-len(targets):])
