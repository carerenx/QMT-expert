"""Contemporaneous eligibility sets for V168 matched date controls."""
import numpy as np
from priority_core import rankings


def orders(m,signals):
    idx = {c:i for i,c in enumerate(m.codes)}
    amounts = m.amount.to_numpy()
    result = {}
    for event in signals.itertuples():
        i = m.days.get_loc(event.day)
        assert i>=20
        data = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                    turnover=amounts[i-20:i])
        order = rankings(data)[event.mode]
        eligible = []
        for c in order:
            j = idx[c]
            price = m.bars[i,30,j,3]
            if 3<price<90 and m.bars[i,30,j,4]>0 and abs(price/m.reference[i,j]-1)<.093:
                eligible.append(c)
        assert len(eligible)==event.qualified and len(set(eligible))==len(eligible)>=10
        assert eligible[:5]==event.picks.split()
        result[event.day] = eligible
    assert len(result)==len(signals)
    return result


def choose(candidates,mode,rule,rng):
    assert len(set(candidates))==len(candidates)>=10 and mode in ("dip","jump")
    assert rule in ("original","next","dip","jump","random")
    if rule=="random":
        return [candidates[j] for j in sorted(rng.choice(len(candidates),5,replace=False))]
    if rule in ("next",mode):
        return candidates[5:10]
    return candidates[:5]


def alternate(experiment,order,rule,pool_no,trial):
    original,limits,rounds = experiment
    plans = original.copy()
    rng = np.random.default_rng([168,pool_no,trial])
    choices = []
    for day,mode,i,n,hold in rounds:
        candidates = order[day]
        assert plans.iloc[i:i+n].values.tolist()==[candidates[:5]]*n
        names = choose(candidates,mode,rule,rng)
        assert len(set(names))==5
        plans.iloc[i:i+n] = [names]*n
        choices.append(dict(day=day,mode=mode,eligible=len(candidates),picks=" ".join(names),
                            overlap=len(set(names)&set(candidates[:5]))))
    assert original.eq("cash").equals(plans.eq("cash"))
    return (plans,limits,rounds),choices
