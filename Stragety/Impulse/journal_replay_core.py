"""Inject audited simulated outcomes at V137 model receipt times. V151.md, no account access."""
from collections import defaultdict
from order_journal import apply
from order_guard import reserve


def events(day,orders,fills):
    reports = defaultdict(list)
    starts = defaultdict(list)
    totals = dict(multi=0,delayed=0,partial=0)
    groups = defaultdict(list)
    for item in fills:
        groups[item.start,item.code].append(item)
    for order in orders:
        k = f"{day}/{order.minute}/{order.code}"
        legs = groups.pop((order.minute,order.code),[])
        qty = sum(abs(int(t.qty)) for t in legs)
        assert sum(t.qty for t in legs)==order.qty and qty==abs(order.qty)
        assert abs(sum(t.fee for t in legs)-order.fee)<1e-6
        assert abs(sum(t.qty*t.price for t in legs)-order.qty*order.price)<1e-5
        starts[order.minute].append(dict(key=k,code=order.code,side=int(order.side),
                                          qty=int(order.submit),limit=float(order.limit)))
        totals["multi"] += int(len(legs)>1)
        totals["delayed"] += int(any(t.minute>order.minute for t in legs))
        totals["partial"] += int(0<qty<order.submit)
        if sum(abs(t.qty) for t in legs if t.minute==order.minute)<order.submit:
            reports[order.minute+1].append(dict(key=k,kind="cancel_requested"))
        for t in legs:
            assert t.detail==t.minute+2 and order.minute<=t.minute<=order.minute+10
            reports[t.detail].append(dict(key=k,kind="trade",trade_id=k+"/"+str(t.minute),
                                          qty=abs(int(t.qty)),price=float(t.price),fee=float(t.fee)))
        if qty==order.submit:
            reports[legs[-1].minute+1].append(dict(key=k,kind="filled",qty=qty))
        else:
            reports[order.minute+11].append(dict(key=k,kind="canceled",qty=qty))
    assert not groups
    return starts,reports,totals


def quote(m,i,minute,code,*,age=2):
    if type(age) is not int or age not in (2,3) or minute<age:
        raise ValueError("bad minute quote age")
    j = m.codes.index(code)
    return dict(day=str(m.days[i].date()),code=code,minute=minute-age,reference=float(m.reference[i,j]),
                close=float(m.bars[i,minute-age,j,3]),volume=float(m.bars[i,minute-age,j,4]))


def exercise(db,m,i,opening,targets,orders,fills):
    day = str(m.days[i].date())
    starts,reports,stats = events(day,orders,fills)
    stats.update(pinned=0,unequal=0,old_reject=0,old_limit=0)
    snapshot = None
    slot = 0.
    used = defaultdict(float)
    begin = 60 if set(opening)-set(targets) else 41
    minutes = set(starts)|set(reports)
    if set(targets)-set(opening):
        minutes.add(begin)
    for minute in sorted(minutes):
        for info in reports.get(minute,[]):
            result = apply(db,day,"report",**info)
            if info["kind"]=="trade":
                again = apply(db,day,"report",**info)
                assert result==again
                order = result["state"]["orders"][info["key"]]
                if order["side"]==1:
                    used[order["code"]] += info["qty"]*info["price"]+info["fee"]
        if minute==begin and set(targets)-set(opening):
            old = apply(db,day,"inspect")
            state = old["state"]
            if not old["unsettled"] and not set(state["positions"])-set(targets):
                snapshot = dict(minute=minute,quotes={c:quote(m,i,minute,c) for c in targets})
                slot = state["cash"]/(5-len(state["positions"]))
                answer = apply(db,day,"budget",**snapshot)
                assert answer["created"]
                stats["pinned"] = 1
                values = answer["state"]["initial_budget"].values()
                stats["unequal"] = int(any(abs(v-slot)>1e-6 for v in values))
        for item in starts.get(minute,[]):
            result = apply(db,day,"intent",**item)
            assert result["created"]
            repeated = apply(db,day,"intent",**item)
            assert not repeated["created"] and result["state"]==repeated["state"]
            if item["side"]==1:
                code = item["code"]
                required = reserve(result["state"],item["qty"]*item["limit"])+used[code]
                stats["old_reject"] += int(required>slot+1e-6)
                stats["old_limit"] = max(stats["old_limit"],required-slot)
    if snapshot is not None:
        current = apply(db,day,"inspect")
        repeated = apply(db,day,"budget",**snapshot)
        assert not repeated["created"] and current["state"]==repeated["state"]
        for c,v in current["state"]["initial_budget"].items():
            assert abs(v-used[c]-current["state"]["budget"][c])<1e-5
    return stats
