"""V219 static ranking. No historical trading results are used for selection."""
from pathlib import Path
import pandas as pd
from selection_core import features_2020,score_2020

LOCK = Path(__file__).with_name("V210_pools.csv")


def combine(score,amount,outside,n=98):
    assert n>0 and len(score)==len(amount)==len(set(score)) and set(score)==set(amount)
    assert len(score)>=n and len(set(outside))==len(outside) and set(score).isdisjoint(outside)
    ranked = pd.DataFrame(index=sorted(set(score[:n])|set(amount[:n])))
    ranked.index.name = "code"
    ranked["score_rank"] = [score.index(c)+1 for c in ranked.index]
    ranked["amount_rank"] = [amount.index(c)+1 for c in ranked.index]
    ranked["rank_sum"] = ranked.score_rank+ranked.amount_rank
    ranked = ranked.sort_values("rank_sum",kind="stable")
    ranked["chosen"] = range(1,len(ranked)+1)
    ranked["chosen"] = ranked.chosen<=n
    selected = ranked.index[:n].tolist()+list(outside)
    return ranked,selected


def formation():
    universe = features_2020()
    score = score_2020(universe).index.tolist()
    annual = universe.sort_index().sort_values("turnover",ascending=False,kind="stable")
    amount = annual[annual.index300].index.tolist()
    outside = annual[~annual.index300].index[:7].tolist()
    assert len(score)==len(amount)==271 and len(outside)==7
    ranked,names = combine(score,amount,outside)
    inputs = pd.read_csv(LOCK,dtype=str)
    assert amount[:98]+outside==inputs.turnover.tolist()
    assert score[:98]+outside==inputs.turn7.tolist()
    assert len(names)==len(set(names))==105
    return ranked,pd.DataFrame(dict(blend=names,turn7=inputs.turn7,turnover=inputs.turnover))


def compare(reference,base,other,members):
    assert reference.index.is_unique and reference.index.equals(base.index) and reference.index.equals(other.index)
    rows = []
    for d in reference.index:
        mode = reference.at[d,"mode"]
        assert base.at[d,"mode"]==other.at[d,"mode"]==mode
        target = set(reference.at[d,"picks"].split())
        before = set(base.at[d,"picks"].split())
        now = set(other.at[d,"picks"].split())
        assert len(now)==len(before)==len(target)==5 and now<=members
        added = (now-before)&target
        removed = (before-now)&target
        actual = len(now&target)
        assert actual-len(before&target)==len(added)-len(removed)
        rows.append(dict(day=d,mode=mode,inside=len(members&target),actual=actual,full=actual==5,
                         picks=other.at[d,"picks"],displaced=" ".join(sorted((members&target)-now)),
                         added=" ".join(sorted(added)),removed=" ".join(sorted(removed)),
                         gain=len(added),loss=len(removed),different=len(now-before)))
    return pd.DataFrame(rows)
