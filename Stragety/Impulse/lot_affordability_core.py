"""First-batch cash checks for an empty simulated account. V214.md. No I/O."""
from decimal import Decimal,ROUND_FLOOR
from order_guard import guard,stock,number


def value(x):
    guard(number(x) and x>0,"invalid positive amount")
    return Decimal(str(x))


def lot(reference,price=None):
    maximum = value(reference)*Decimal("1.095")
    if price is not None:
        maximum = min(maximum,value(price)*Decimal("1.01"))
    gross = (maximum*100+Decimal(".00000001")).to_integral_value(rounding=ROUND_FLOOR)
    guard(gross>0,"invalid buy price")
    cost = gross*Decimal("1.00152")+max(Decimal(5),gross*Decimal(".0003"))
    # The allocation module advances one cent even on exact-cent boundaries.
    reserve = ((cost*102+Decimal(".000001")).to_integral_value(rounding=ROUND_FLOOR)+1)/100
    return dict(limit=gross/100,cost=cost,reserve=reserve)


def evaluate(mode,cash,names,references,prices=None):
    guard(mode in ("jump","dip") and len(names)==len(set(names))==5 and all(stock(c) for c in names),
          "need a direction and five distinct stocks")
    guard(set(names)<=set(references) and (prices is None or set(names)<=set(prices)),"missing quote")
    costs = {c:lot(references[c],None if prices is None else prices[c]) for c in names}
    money = value(cash)
    available = money/2 if mode=="dip" else money
    total = sum(row["reserve"] for row in costs.values())
    largest = max(row["cost"] for row in costs.values())
    nominal = sum(row["cost"] for row in costs.values())
    minimum = max(total*(2 if mode=="dip" else 1),4*largest)
    return dict(check=money<=minimum,threshold=float(minimum),exposure=float(available),cost=float(nominal),
                reserve=float(total),total_check=available<=total,single_check=money<=4*largest,
                largest=float(largest),codes=list(names))


def prior_cases(mode,cash,line,previous):
    guard(len(set(line))==len(line) and set(line)<=set(previous),"invalid prior order")
    for c in line:
        guard(stock(c),"invalid symbol")
        value(previous[c])
    near = [c for c in line if 3<previous[c]<90][:5]
    feasible = [c for c in line if value(previous[c])*Decimal("1.093")>=3
                and value(previous[c])*Decimal(".907")<=90]
    expensive = sorted(feasible,key=previous.__getitem__,reverse=True)[:5]
    return dict(estimate=evaluate(mode,cash,near,previous,previous) if len(near)==5 else None,
                ceiling=evaluate(mode,cash,expensive,previous) if len(expensive)==5 else None)
