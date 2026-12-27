"""Conditional bounds for outstanding simulated receipts, not available balances. V227.md."""
from collections import Counter
from decimal import Decimal,ROUND_CEILING
from order_guard import guard


def estimate(units,limit,stress):
    if not units:
        return Decimal(0)
    gross = units*Decimal(str(limit))
    factor = Decimal("1.00152") if stress else Decimal("1.00052")
    commission = max(Decimal(5),gross*Decimal(".0003"))
    return (gross*factor+commission).quantize(Decimal(".01"),rounding=ROUND_CEILING)


def outstanding(previous,result):
    orders = previous["orders"]
    terminal = result["terminal"]
    guard(set(terminal)==set(orders),"unknown receipt set")
    quantities = Counter()
    for key,qty,price,fee in result["fills"].values():
        guard(key in orders and type(qty) is int and qty>0,"invalid fill")
        quantities[key] += qty
    items = []
    buy_total = Decimal(0)
    for key in sorted(orders):
        order = orders[key]
        received = quantities[key]
        final = terminal[key]
        guard(0<=received<=order["qty"],"receipt quantity exceeded")
        if final is not None:
            guard(received<=final[1]<=order["qty"],"terminal quantity exceeded")
            if received==final[1]:
                continue
        upper = (order["qty"] if final is None else final[1])-received
        lower = 0 if final is None else upper
        reserve = None
        if order["side"]==1:
            amount = estimate(upper,order["limit"],previous["stress"])
            buy_total += amount
            reserve = float(amount)
        items.append(dict(key=key,code=order["code"],side=order["side"],details_received=received,
                          needs_terminal=final is None,unposted_min=lower,unposted_max=upper,
                          simulated_buy_ceiling=reserve))
    guard([v["key"] for v in items]==sorted(result["pending"]),"unresolved list mismatch")
    return dict(receipts=items,simulated_buy_ceiling=float(buy_total),cash_is_available_balance=False)


def validate_bounds(initial,stopped,end,later,side,change):
    """Retrospective checks only. The stop report was computed without future fills."""
    assert not end["receipts"] and end["simulated_buy_ceiling"]==0
    assert not stopped["cash_is_available_balance"]
    rows = {r["key"]:r for r in stopped["receipts"]}
    by_key = Counter()
    for leg in later:
        by_key[f"{leg.start}/{leg.code}"] += abs(leg.qty)
    assert set(by_key)<=set(rows)
    before = Decimal(0)
    tightened = 0
    fixed = 0
    for key,row in rows.items():
        actual = by_key[key]
        assert row["side"]==side and row["unposted_min"]<=actual<=row["unposted_max"]
        if not row["needs_terminal"]:
            fixed += 1
            assert actual==row["unposted_min"]==row["unposted_max"]
        old = initial["orders"][key]
        full = old["qty"]-row["details_received"]
        assert full>=row["unposted_max"]
        tightened += int(full>row["unposted_max"])
        if side==1:
            before += estimate(full,old["limit"],initial["stress"])
            paid = sum(x.qty*x.price+x.fee for x in later if f"{x.start}/{x.code}"==key)
            assert 0<=paid<=row["simulated_buy_ceiling"]+1e-6
        else:
            assert row["simulated_buy_ceiling"] is None
    ceiling = stopped["simulated_buy_ceiling"]
    assert 0<=ceiling<=float(before)+1e-6
    if side==1:
        assert -1e-6<=-change<=ceiling+1e-6
    else:
        assert not ceiling
    return dict(known=fixed,narrow=tightened,ceiling=ceiling,old_ceiling=float(before),
                tighter=ceiling<float(before)-1e-6,unknown=len(rows)-fixed,recorded_cash=stopped["cash"])
