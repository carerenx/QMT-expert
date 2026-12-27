"""Two-order decomposition and exact switch effects. See V173.md."""
from itertools import permutations
from statistics import mean


def combinations_of_switches(old,new):
    assert len(old)==len(new)==5
    changes = sorted(old^new)
    assert len(changes)<=8
    return {mask:old^{c for i,c in enumerate(changes) if mask&(1<<i)}
            for mask in range(1<<len(changes))}


def breakdown(changes,gains):
    assert sorted(set(changes))==changes
    assert set(gains)==set(range(1<<len(changes)))
    contributions = [[] for c in changes]
    for route in permutations(range(len(changes))):
        mask = 0
        for i in route:
            following = mask|(1<<i)
            contributions[i].append(gains[following]-gains[mask])
            mask = following
    rows = [dict(code=c,average=mean(values),worst=min(values),best=max(values),orders=len(values))
            for c,values in zip(changes,contributions,strict=True)]
    assert abs(sum(r["average"] for r in rows)-(gains[len(gains)-1]-gains[0]))<1e-10
    return rows


def cross(endpoints):
    a,b = endpoints["strict"]
    c,d = endpoints["sell"]
    selection = ((b-a)+(d-c))/2
    execution = ((c-a)+(d-b))/2
    assert abs(d-a-selection-execution)<1e-10
    return dict(strict_strict=a,sell_strict=b,strict_sell=c,sell_sell=d,diagonal=d-a,
                list_first=b-a,exec_second=d-b,exec_first=c-a,list_second=d-c,
                list_effect=selection,exec_effect=execution,interaction=d-c-b+a)
