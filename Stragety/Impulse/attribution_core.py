"""Daily holdings attribution with dividends and partial sales. See V138.md and V142.md."""
from math import floor,log,log1p
import pandas as pd


def contributions(m,daily,fills,labels):
    assert daily.index.tolist()==list(labels)
    idx = {c:j for j,c in enumerate(m.codes)}
    trades = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    position = {}
    owner = {}
    prior = 30000.
    rows = []
    for offset,d in enumerate(daily.index):
        i = m.days.get_loc(d)
        plan = labels[d]
        today = trades.pop(d,[])
        names = set(position)|{a.code for a in today}
        steps = {}
        for c in sorted(names):
            j = idx[c]
            qty = position.get(c,0)
            before = qty*m.close[i-1,j]
            rights = qty*m.div[i,j]
            position[c] = floor(qty*m.split[i,j]+1e-8)
            if c not in owner:
                assert c in plan["targets"] and plan["event"]
                owner[c] = (plan["event"],plan["mode"])
            steps[c] = dict(event=owner[c][0],branch=owner[c][1],opening=before,
                            dividend=rights,flow=0.,fee=0.,exiting=c not in plan["targets"],
                            residual=bool(offset and qty and c not in labels[daily.index[offset-1]]["targets"]))
        for a in today:
            c = a.code
            position[c] += a.qty
            assert position[c]>=0
            steps[c]["flow"] -= a.qty*a.price
            steps[c]["fee"] += a.fee
        nav = daily.nav.iloc[offset]
        delta = nav-prior
        factor = log1p(delta/prior)/delta if delta else 1/prior
        pnl = 0.
        for c,s in steps.items():
            value = position[c]*m.close[i,idx[c]]
            gain = value-s["opening"]+s["dividend"]+s["flow"]-s["fee"]
            pnl += gain
            rows.append(dict(day=d,code=c,ending=value,pnl=gain,logpart=gain*factor,**s))
            if not position[c]:
                del position[c]
                del owner[c]
        assert abs(delta-pnl)<1e-5, (d,pnl,delta)
        assert len(set(position)-set(plan["targets"]))==daily.stranded.iloc[offset]
        assert abs(sum(n*m.close[i,idx[c]] for c,n in position.items())+
                   daily.cash.iloc[offset]+daily.due.iloc[offset]-nav)<1e-5
        prior = nav
    assert not trades
    table = pd.DataFrame(rows)
    assert abs(table.logpart.sum()-log(prior/30000.))<1e-8
    assert abs(table.pnl.sum()-(prior-30000.))<1e-5
    return table
