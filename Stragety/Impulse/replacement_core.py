"""Rebuild five names from the previously known ranking at each V81 trigger."""
import pandas as pd
from priority_core import rankings


def eligible_events(m,labels):
    pool_index = {c:i for i,c in enumerate(m.codes)}
    events = {}
    amount = m.amount.to_numpy()
    for label in labels.values():
        day = label["event"]
        if day is None or day in events:
            continue
        i = m.days.get_loc(day)
        assert i>=20 and m.days[i-20]>=pd.Timestamp("2020-01-01")
        prior = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],turnover=amount[i-20:i])
        order = rankings(prior)[label["mode"]]
        ranked = []
        for c in order:
            j = pool_index[c]
            px = m.bars[i,30,j,3]
            if m.bars[i,30,j,4]>0 and 3<px<90 and abs(px/m.reference[i,j]-1)<.093:
                ranked.append(c)
        assert tuple(ranked[:5])==label["targets"]
        events[day] = ranked
    return events


def replace(labels,events,remove,cutoff):
    calendar = {}
    choices = {}
    changes = []
    for day,label in labels.items():
        event = label["event"]
        if not event:
            calendar[day] = ["cash"]*5
            continue
        assert event<=day and tuple(events[event][:5])==label["targets"]
        if event not in choices:
            excluded = remove if event>=cutoff else set()
            targets = [c for c in events[event] if c not in excluded][:5]
            if len(targets)!=5 or len(set(targets))!=5:
                raise ValueError("incomplete target list")
            choices[event] = targets
            if tuple(targets)!=label["targets"]:
                changes.append(dict(event=event,first=day,branch=label["mode"],
                                    dropped=" ".join(c for c in label["targets"] if c not in targets),
                                    added=" ".join(c for c in targets if c not in label["targets"])))
        calendar[day] = choices[event]
    plans = pd.DataFrame.from_dict(calendar,orient="index")
    plans.index = pd.to_datetime(plans.index)
    return plans,changes


def leaders(table,through):
    past = table.loc[table.day<=through]
    assert len(past)>0 and past.day.min()>="2021-01-01"
    return past.groupby("code").logpart.sum().sort_values(ascending=False,kind="stable").index.tolist()
