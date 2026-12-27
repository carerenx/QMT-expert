"""Paired choices on an eligible set with one stock absent. See V171.md."""
import numpy as np


def matched_names(order,picks,code,seed):
    assert len(order)==len(set(order))>=11
    assert len(picks)==len(set(picks))==5 and set(picks)<=set(order)
    assert picks==[c for c in order if c in picks]
    if code not in picks:
        return picks.copy(),None
    outside = [c for c in order if c not in picks]
    index = int(np.random.default_rng(seed).integers(len(outside)))
    new = outside[index]
    final = [c for c in order if c!=code and (c in picks or c==new)]
    assert len(final)==5 and len(set(picks)&set(final))==4
    return final,new


def revised(inputs,source,pool_no,code,name):
    original,limits,rounds = inputs.experiment
    plans = original.copy()
    rows = []
    for day,mode,i,n,hold in rounds:
        order = inputs.ranking[day]
        remaining = [c for c in order if c!=code]
        assert len(remaining)>=10
        if name=="top":
            picks = order[:5]
            chosen = remaining[:5]
        elif name=="next":
            picks = order[5:10]
            chosen = remaining[5:10]
        else:
            trial = int(name[1:])
            picks = source[name][day].split()
            seed = [171,pool_no,int(code),trial,int(day.replace("-",""))]
            chosen,_ = matched_names(order,picks,code,seed)
            assert (picks!=chosen)==(code in picks)
        assert len(set(chosen))==len(chosen)==5 and code not in chosen
        plans.iloc[i:i+n] = [chosen]*n
        rows.append(dict(day=day,mode=mode,eligible=len(remaining),path=name,excluded=code,
                         prior=" ".join(picks),picks=" ".join(chosen),changed=chosen!=picks))
    assert plans.eq("cash").equals(original.eq("cash"))
    return (plans,limits,rounds),rows
