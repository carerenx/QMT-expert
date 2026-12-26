"""Retrospective index boundary diagnostics, V143.md. No brokerage access."""
import pandas as pd

FOCUS = "2021-02-10"


def exchange(pools,ranking):
    old = set(pools["original"])
    new = set(pools["combined"])
    assert ranking.is_unique and set(ranking[:105])==new
    outside = old-set(ranking)
    donors = [c for c in ranking[:105] if c not in old][-7:]
    assert len(old)==len(new)==105 and len(old & new)==68
    assert len(outside)==len(donors)==7
    swap = set(donors)
    return dict(original=sorted(old),combined=sorted(new),minus=sorted(old-outside),
                plus=sorted(new|outside),old_swap=sorted((old-outside)|swap),
                new_swap=sorted((new-swap)|outside))


def restore_one(plans,signals,old_plans,old_signals):
    assert plans.index.equals(old_plans.index)
    assert signals[["day","mode"]].equals(old_signals[["day","mode"]])
    focus = signals.day==FOCUS
    assert focus.sum()==1 and signals.loc[focus,"mode"].item()=="jump"
    updated = signals.copy()
    updated.loc[focus] = old_signals.loc[focus]
    result = plans.copy()
    start = plans.index.get_loc(pd.Timestamp(FOCUS))
    keep = slice(start,start+3)
    assert len(plans.iloc[keep])==3
    for frame,events in [(plans,signals),(old_plans,old_signals)]:
        chosen = events.loc[focus,"picks"].item().split()
        assert frame.iloc[keep].values.tolist()==[chosen]*3
    result.iloc[keep] = old_plans.iloc[keep]
    return result,updated
