"""Historical change-review queues for V222. No fills or transport."""
from math import ceil
from lead_order_core import lists


def prepare(m):
    for i in range(19,len(m.days)-11):
        if str(m.days[i].date())<"2020-12-31":
            continue
        past = slice(i-19,i+1)
        ranks = lists(m.codes,m.close[past],m.reference[past],11)
        yield str(m.days[i+11].date()),str(m.days[i].date()),ranks


def priorities(ranks,distinct):
    a = {c:j for j,c in enumerate(ranks["dip"],1)}
    b = {c:j for j,c in enumerate(ranks["jump"],1)}
    assert set(a)==set(b) and set(distinct)<=set(a)
    assert len(a)==len(ranks["dip"])==len(ranks["jump"])
    assert len(distinct)==len(set(distinct))>0
    def key(c):
        return min(a[c],b[c]),a[c]+b[c],c
    quota = ceil(len(distinct)/3)
    picked = sorted(distinct,key=key)[:quota]
    return {k:[c for c in picked if min(a[c],b[c])<=k] for k in (len(a),10,5)}


def assess(row,target,unique):
    tracked = row["watch"].split()
    assert len(tracked)==len(set(tracked)) and set(tracked)<=unique
    assert row["asof"]<row["day"] and len(target)==5
    goal = target&unique
    viewed = goal&set(tracked)
    return dict(**row,seats=len(goal),hit=len(viewed),miss=" ".join(sorted(goal-viewed)),
                active=bool(goal),empty=not tracked,seen=len(tracked),unused=len(tracked)-len(viewed))
