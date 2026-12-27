"""V232. One universe at a time, with no reference membership or trading instructions."""
from change_watch_core import priorities
from change_update_core import rank_at


def ordered(ranks):
    dip = {c:j for j,c in enumerate(ranks["dip"],1)}
    jump = {c:j for j,c in enumerate(ranks["jump"],1)}
    assert set(dip)==set(jump) and len(dip)==len(ranks["dip"])==len(ranks["jump"])>10
    return sorted(dip,key=lambda c:(min(dip[c],jump[c]),dip[c]+jump[c],c))


def build(first,last):
    assert first["jump"]==last["jump"]
    early = ordered(first)
    late = ordered(last)
    quota = (len(early)+2)//3
    initial = early[:quota]
    assert initial==priorities(first,set(early))[len(early)]
    added = [c for c in last["dip"][:10] if c not in initial]
    updated = initial+added
    assert len(set(updated))==len(updated)
    return dict(start=initial,update=updated,late=late[:quota],equal=late[:len(updated)])


def forecast(m):
    for i in range(30,len(m.days)):
        asof = str(m.days[i-11].date())
        if asof<"2020-12-31":
            continue
        first = rank_at(m,i,11)
        last = rank_at(m,i,1)
        data = build(first,last)
        yield str(m.days[i].date()),asof,str(m.days[i-1].date()),data,first,last
