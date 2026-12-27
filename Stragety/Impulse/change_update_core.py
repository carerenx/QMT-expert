"""Timing-only V231 comparison. Compute each partial rank from completed sessions only."""
import numpy as np
from change_watch_core import priorities
from lead_order_core import lists

POLICIES = ("start","five","three","last","daily")


def rank_at(m,i,lead):
    assert type(lead) is int and 1<=lead<=11
    end = i-lead+1
    assert end>=20
    ranks = lists(m.codes,m.close[end-20:end],m.reference[end-20:end],lead)
    # Cross-check the known part of the score window without reading any later closes.
    ratio = m.close[i-20:end,1:]/m.reference[i-20:end,1:]
    assert len(ratio)==21-lead
    std = np.log(ratio).std(axis=0,ddof=1)
    assert ranks["dip"]==[m.codes[j+1] for j in np.argsort(-std,kind="stable")]
    return ranks


def sequence(m,i):
    ranks = {lead:rank_at(m,i,lead) for lead in range(11,0,-1)}
    assert all(entry["jump"]==ranks[11]["jump"] for entry in ranks.values())
    return ranks


def updates(ranks,unique):
    assert set(ranks)==set(range(1,12))
    base = priorities(ranks[11],unique)[105]
    baseline = set(base)
    first = {}
    extra = {}
    for lead in range(10,0,-1):
        queue = [c for c in ranks[lead]["dip"][:10] if c in unique and c not in baseline]
        assert len(queue)==len(set(queue))
        extra[lead] = queue
        for code in queue:
            first.setdefault(code,lead)
    lists_by_rule = dict(start=[],five=extra[5],three=extra[3],last=extra[1],daily=list(first))
    assert all(set(group)<=set(first) for group in lists_by_rule.values())
    return base,lists_by_rule,first,extra


def trace(code,extra):
    return [lead for lead in range(10,0,-1) if code in extra[lead]]
