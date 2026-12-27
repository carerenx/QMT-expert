"""Offline, single-session order reconciliation. No transport, credentials or broker SDK."""
from datetime import date
from math import isfinite


def guard(ok,reason):
    if not ok:
        raise ValueError(reason)


def quote_age(account):
    age = account.get("quote_age",2)
    guard(type(age) is int and age in (2,3),"bad minute quote age")
    return age


def stock(code):
    return isinstance(code,str) and len(code)==6 and code.isascii() and code.isdigit() and code[:3] in (
        "600","601","603","605","000","001","002","003")


def number(x):
    return type(x) in (int,float) and isfinite(x)


def start(day,cash,positions,targets,stress=False):
    guard(date.fromisoformat(day).isoformat()==day and day>="2020-01-01","invalid day")
    guard(number(cash) and cash>=0 and type(stress) is bool,"invalid account")
    guard(len(positions)<=5 and all(stock(c) and type(q) is int and q>0 for c,q in positions.items()),"bad opening")
    guard(len(set(targets))==len(targets)<=5 and all(stock(c) for c in targets),"bad targets")
    return dict(day=day,cash=cash,positions=dict(positions),sellable=dict(positions),targets=list(targets),
                opening=list(positions),stress=stress,orders={},fills={},budget=None,halt=None)


def unsettled(order):
    return order["final"] is None or order["filled"]!=order["final"][1]


def active(state):
    return {k:v for k,v in state["orders"].items() if unsettled(v)}


def reserve(state,gross):
    return gross*(1.00052+.001*state["stress"])+max(5.,gross*.0003)


def free_cash(state):
    return state["cash"]-sum(reserve(state,(o["qty"]-o["filled"])*o["limit"])
                             for o in active(state).values() if o["side"]==1 and o["qty"]>o["filled"])


def refill_day(state):
    """Only V164 may buy an existing target, once on day four without exits."""
    if not (state.get("stepped") and state.get("mode")=="dip" and state.get("remaining")==8
            and set(state["opening"])<=set(state["targets"])):
        return False
    from recovery_checkpoint import POLICIES,exposure
    return state.get("budget_policy") in POLICIES and exposure(state)==1.


def prepare(state,key,code,side,qty,limit):
    """Record one intent before any external action. False means no new intent."""
    guard(not state["halt"],"reconciliation required")
    guard(isinstance(key,str) and key and stock(code) and type(side) is int and side in (-1,1),"invalid order")
    guard(type(qty) is int and qty>0 and number(limit) and limit>0,"invalid amount")
    request = dict(code=code,side=side,qty=qty,limit=limit)
    if key in state["orders"]:
        existing = state["orders"][key]
        guard(all(existing[k]==v for k,v in request.items()),"intent conflict")
        return False
    pending = active(state)
    guard(not any(o["code"]==code for o in pending.values()),"unsettled order")
    if side<0:
        available = state["sellable"].get(code,0)
        guard(code not in state["targets"] and qty<=available and (qty%100==0 or qty==available),"not sellable")
    else:
        guard(code in state["targets"] and qty%100==0,"not a new target")
        if code in state["opening"]:
            guard(refill_day(state) and "budget_stamp" in state and state["budget"] is not None
                  and code in state["budget"] and not state["sealed"],"not a new target")
        guard(not set(state["positions"])-set(state["targets"]) and
              not any(o["side"]<0 for o in pending.values()),"sale incomplete")
        budgets = state["budget"]
        if budgets is None:
            slots = 5-len(state["positions"])
            guard(slots>0,"no slot")
            budgets = dict.fromkeys(set(state["targets"])-set(state["positions"]),state["cash"]/slots)
        guard(reserve(state,qty*limit)<=min(free_cash(state),budgets[code])+1e-6,"cash or slot exceeded")
        state["budget"] = budgets
    state["orders"][key] = dict(**request,filled=0,final=None,cancel="none")
    return True


def report(state,key,kind,qty=None,trade_id="",price=None,fee=None):
    """Terminal totals and execution detail can arrive in either order."""
    try:
        guard(key in state["orders"],"unknown intent")
        o = state["orders"][key]
        if kind in ("cancel_requested","cancel_failed"):
            guard(qty in (None,0),"unexpected cancel quantity")
            if o["final"] is None:
                o["cancel"] = kind
            return
        guard(type(qty) is int and 0<=qty<=o["qty"],"invalid quantity")
        if kind in ("canceled","filled","rejected"):
            guard((kind=="filled" and qty==o["qty"]) or (kind=="rejected" and qty==0)
                  or (kind=="canceled" and qty<o["qty"]),"invalid terminal")
            guard(qty>=o["filled"] and o["final"] in (None,[kind,qty]),"terminal mismatch")
            o["final"] = [kind,qty]
            return
        guard(kind=="trade" and isinstance(trade_id,str) and trade_id and qty>0,"invalid execution")
        guard(number(price) and price>0 and number(fee) and fee>=0,"invalid trade value")
        info = [key,qty,price,fee]
        if trade_id in state["fills"]:
            guard(state["fills"][trade_id]==info,"execution conflict")
            return
        total = o["filled"]+qty
        guard(total<=o["qty"] and (not o["final"] or total<=o["final"][1]),"overfill or late conflict")
        code = o["code"]
        side = o["side"]
        guard(side*(price-o["limit"])<=1e-8,"price beyond limit")
        cost = side*qty*price+fee
        remaining = state["positions"].get(code,0)+side*qty
        guard(remaining>=0 and state["cash"]-cost>=-1e-5,"position or cash mismatch")
        if side>0:
            guard(state["budget"][code]-cost>=-1e-5,"slot exceeded")
            state["budget"][code] -= cost
        else:
            state["sellable"][code] -= qty
            if not state["sellable"][code]:
                del state["sellable"][code]
        state["cash"] -= cost
        if remaining:
            state["positions"][code] = remaining
        else:
            state["positions"].pop(code,None)
        state["fills"][trade_id] = info
        o["filled"] = total
    except ValueError as exc:
        state["halt"] = str(exc)
        raise


def reconcile(state,cash,positions,sellable,open_keys):
    """Only approve a settled snapshot of the isolated model account."""
    valid = all(type(snapshot) is dict and all(stock(c) and type(q) is int and q>0
                for c,q in snapshot.items()) for snapshot in (positions,sellable))
    ok = (valid and not active(state) and type(open_keys) is list and not open_keys and number(cash) and abs(cash-state["cash"])<=1e-5
          and positions==state["positions"] and sellable==state["sellable"])
    if not ok:
        state["halt"] = "snapshot mismatch"
    return ok and not state["halt"]
