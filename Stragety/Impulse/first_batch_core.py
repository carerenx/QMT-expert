"""First simulated batch only, with no fills or market access. See V204.md."""
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from order_guard import free_cash,guard
from order_journal import initialize,apply
from counter_quote_core import instant,limits
from quotes94 import CODES

CASH = 50000.


def build(day,code,row,minute):
    guard(row["label"]==instant(day,minute).strftime("%H%M"),"wrong quote time")
    guard(type(row["volume"]) is int and row["volume"]>=0,"invalid volume")
    data = dict(code=code,day=day,minute=minute,reference=float(row["reference"]),
                close=float(row["close"]),volume=row["volume"])
    return data


def reconcile(orders,state,snapshots):
    budget = state["initial_budget"]
    guard(not state["halt"] and len(budget)==len(state["targets"])==5,"missing budget")
    guard(free_cash(state)>=-1e-6 and not state["fills"],"invalid unfilled balance")
    ratio = .5 if state["mode"]=="dip" else 1.
    guard(sum(budget.values())<=CASH*ratio+1e-5 and max(budget.values())<=CASH*.25+1e-5,"budget exceeded")
    requests = {req[1]:req for req in orders}
    guard(len(requests)==len(orders)==len(state["orders"]) and set(requests)<=set(budget),"unknown request")
    rows = []
    reserved = Decimal(0)
    for code in state["targets"]:
        row = snapshots[code]
        price = Decimal(row["close"])
        volume = row["volume"]
        caps = limits(dict(reference=Decimal(row["reference"]),close=price,volume=volume))
        limit = caps["buy"]
        guard(limit>0,"invalid buy limit")
        cash = Decimal(str(budget[code]))
        affordable = 0
        while True:
            gross = (affordable+100)*limit
            cost = gross*Decimal("1.00152")+max(Decimal(5),gross*Decimal(".0003"))
            if cost>cash:
                break
            affordable += 100
        qty = min(affordable,caps["lots"]*100)
        if qty:
            guard(requests.get(code)==(f"41/{code}",code,1,qty,float(limit)),"first batch disagreement")
            gross = qty*limit
            reserved += gross*Decimal("1.00152")+max(Decimal(5),gross*Decimal(".0003"))
        else:
            guard(code not in requests,"unexpected order")
        rows.append(dict(code=code,close=float(price),volume=volume,limit=float(limit),capacity=caps["lots"]*100,
                         slot=budget[code],affordable=affordable,qty=qty,submitted=qty>0))
    guard(abs(float(reserved)+free_cash(state)-CASH)<1e-6,"cash reserve disagreement")
    return rows


def first_batch(bars,day,quotes,age,expected,snapshots):
    previous = bars[-1]["day"]
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"account.db"
        initialize(path,calendar=[previous,day],universe=CODES,budget_policy="limited",stepped=True,
                   quote_age=age,paired_history=bars,day=previous,cash=CASH,positions={},targets=[],stress=True)
        account = dict(day=day,cash=CASH,positions={},sellable={},open_keys=[])
        start = apply(path,previous,"roll",account=account,actions={},quotes=quotes)["state"]
        guard(start["targets"]==expected["targets"] and start["mode"]==expected["mode"]
              and start.get("quote_age",2)==age and not start["halt"],"first batch selection changed")
        if start["mode"]=="cash":
            guard(start["finished"] and not start["orders"] and not start["targets"],"cash generated orders")
            return []
        guard(not start["finished"] and start["minute"]==39 and not start["positions"],"not a fresh entry")
        for t in (40,41):
            group = snapshots[t]
            guard(set(group)==set(start["targets"]),"wrong scope")
            snapshot = {c:build(day,c,row,t-age) for c,row in group.items()}
            data = dict(minute=t,quotes=snapshot,reports=[])
            first = apply(path,day,"minute",**data)
            duplicate = apply(path,day,"minute",**data)
            guard(not duplicate["requests"] and not duplicate["created"]
                  and first["state"]==duplicate["state"],"duplicate request")
            if t==40:
                guard(not first["requests"] and first["state"]["budget"] is None,"too early")
        return reconcile(first["requests"],first["state"],snapshots[41])
