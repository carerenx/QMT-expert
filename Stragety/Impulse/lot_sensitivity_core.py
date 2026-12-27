"""V218. Reprice the first simulated order batch over strict cash intervals."""
from decimal import Decimal,ROUND_FLOOR,ROUND_CEILING
from journal_replay_core import quote
from lot_affordability_core import lot
from minute_checkpoint import begin,advance
from order_guard import start


def adjacent(amount):
    assert amount.is_finite() and amount>1
    cent = Decimal(".01")
    low = amount.quantize(cent,rounding=ROUND_CEILING)-cent
    high = amount.quantize(cent,rounding=ROUND_FLOOR)+cent
    assert low<amount<high and high-low<=2*cent
    return float(low),float(high)


def limits(mode,amounts):
    assert mode in ("dip","jump") and len(amounts)==5
    total = sum(a["reserve"] for a in amounts.values())*(2 if mode=="dip" else 1)
    single = 4*max(a["cost"] for a in amounts.values())
    kind = "single" if single>total else "total" if total>single else "tie"
    return max(single,total),kind


def simulate_batch(m,i,mode,names,capital,amounts):
    day = str(m.days[i].date())
    state = start(day,capital,{},names,True)
    state.update(sealed=False,mode=mode,remaining=11 if mode=="dip" else 2,budget_policy="limited",
                 paired=True,morning_reference=m.reference[i].tolist())
    begin(state)
    for t in (40,41):
        quotes = {c:quote(m,i,t,c) for c in names}
        state,orders = advance(state,m.codes,str(t),minute=t,reports=[],quotes=quotes)
        assert not state["halt"] and (t==41 or not orders)
    budget = state["initial_budget"]
    requested = {row[1]:row[3] for row in orders}
    assert set(requested)<=set(names) and len(requested)==len(orders)
    assert max(budget.values())<=capital*.25+1e-6 and sum(budget.values())<=capital*(.5 if mode=="dip" else 1)+1e-6
    short = []
    thin = []
    for c in names:
        if budget[c]<float(amounts[c]["cost"])-1e-8:
            short.append(c)
        if quotes[c]["volume"]<10000:
            thin.append(c)
        assert quotes[c]["volume"]>0
    assert set(requested)==set(names)-set(short)-set(thin)
    return dict(quantities=[requested.get(c,0) for c in names],short=short,thin=thin,cash=capital,
                ready=len(requested),affordable=5-len(short))


def change(base,a,b,threshold,band):
    before = a["quantities"]
    after = b["quantities"]
    assert a["cash"]<b["cash"] and len(before)==len(after)==5
    diff = [y-x for x,y in zip(before,after,strict=True)]
    return dict(**base,band=band,lower=a["cash"],upper=b["cash"],cross=a["cash"]<threshold<b["cash"],
                affordable_low=a["affordable"],affordable_high=b["affordable"],
                ready_low=a["ready"],ready_high=b["ready"],gain=b["ready"]-a["ready"],
                changed=any(diff),reduced=min(diff)<0,expanded=max(diff)>0,
                changes=sum(x!=0 for x in diff),before=" ".join(map(str,before)),after=" ".join(map(str,after)))


def compare_day(m,item,original,capitals):
    names = item.picks.split()
    i = m.days.get_loc(item.day)
    quotes = {c:quote(m,i,41,c) for c in names}
    amounts = {c:lot(r["reference"],r["close"]) for c,r in quotes.items()}
    boundary,kind = limits(item.mode,amounts)
    threshold = float(boundary)
    base = dict(pool=m.pool,day=item.day,mode=item.mode,picks=item.picks,kind=kind,threshold=threshold)
    def run(cash):
        return simulate_batch(m,i,item.mode,names,cash,amounts)
    low,high = adjacent(boundary)
    yield change(base,run(low),run(high),threshold,"edge")
    for center in capitals:
        key = (item.day,center)
        ref = original.loc[key]
        mid = run(center)
        assert ref.picks==item.picks and ref["mode"]==item.mode and ref.snapshot_threshold==threshold
        assert ref.insufficient.split()==mid["short"] and ref.thin.split()==mid["thin"]
        assert ref["count"]==mid["ready"] and ref.absent==5-mid["affordable"]
        assert ref["short"]==bool(mid["short"]) and not ref["empty"]
        a = run(center*99//100)
        b = run(center*101//100)
        yield change(base,a,b,threshold,str(center))
