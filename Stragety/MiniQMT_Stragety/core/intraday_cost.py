"""Shared cost gate and minute fills for offline DayT replay."""
import numpy as np


def fee(price, qty):
    value = price*abs(qty)
    return max(5.,value*.00025)+value*(.00001 if qty>0 else .00051)


def choose(quote, previous, cash, settled, side, fixed, volume):
    if abs(quote/previous-1)>=.08:
        return 0
    for size in ([fixed] if fixed else [100,200]):
        if size>settled or size>volume:
            continue
        qty = side*size
        limit = round(quote*(1+side*.003),2)
        cost = fee(limit,qty)+fee(limit*(1+side*.015),-qty)+size*.02
        if quote*size*.015 < 3*cost:
            continue
        balance = cash-qty*limit-fee(limit,qty)
        reserve = 0.
        if side<0:
            cap = round(previous*1.10,2)
            reserve = cap*size+fee(cap,size)
        if balance>=reserve:
            return qty
    return 0


def session(b,i,cash,slip,settled,move,fixed,policy=None,sell_filter=None):
    mark = b['mark'][i]
    opening = b['open'][i]
    volume = b['volume'][i]
    previous = b['previous'][i]
    peak = np.maximum.accumulate(mark[:210])
    low = np.minimum.accumulate(mark[:210])
    reverse = (peak>=opening[0]*(1+move)) & (mark[:210]<=peak*.99)
    forward = (low<=opening[0]*(1-move)) & (mark[:210]>=low*1.01)
    hits = np.flatnonzero((reverse ^ forward)[9:])
    if not len(hits):
        return []
    start = int(hits[0])+9
    side = -1 if reverse[start] else 1
    qty = choose(mark[start],previous,cash,settled,side,fixed,min(volume[start-4:start+1]))
    if not qty:
        return []
    if qty<0 and sell_filter and not sell_filter(b,i,start):
        return []
    if qty<0 and policy and policy.block(b['history'],i):
        return []
    fills = []
    forced = False
    for j in range(start,235):
        if not fills and j!=start:
            break
        if fills:
            change = (mark[j]/fills[0][2]-1)*side
            if policy and side>0:
                forced = forced or policy.force(j,change)
                if not forced and change > -policy.target(j):
                    continue
            elif j<229 and change>-.015:
                continue
        if min(volume[j],volume[j+1])<abs(qty) or abs(opening[j+1]/previous-1)>=.095:
            continue
        price = round(opening[j+1]+side*.01*slip,2)
        if side*(price-round(mark[j]*(1+side*.003),2))>0:
            continue
        cost = fee(price,qty)
        if cash<qty*price+cost:
            continue
        cash -= qty*price+cost
        fills.append((j+1,qty,price,cost))
        if len(fills)==2:
            break
        qty = -qty
        side = -side
    return fills


def execute(b,i,start,side,cash,slip,size=100):
    if start<0:
        return []
    previous = b['previous'][i]
    quotes = b['mark'][i]
    if abs(quotes[start]/previous-1)>=.08:
        return []
    orders = []
    for j in range(start,235):
        if not orders and j!=start:
            break
        if orders and j<start+15:
            continue
        opening = b['open'][i,j+1]
        if min(b['volume'][i,j:j+2])<size or abs(opening/previous-1)>=.095:
            continue
        qty = size*side
        price = round(float(opening)+side*.01*slip,2)
        if side*(price-round(float(quotes[j])*(1+side*.003),2))>0:
            continue
        cost = fee(price,qty)
        balance = cash-qty*price-cost
        cap = round(previous*1.10,2)
        reserve = size*cap+fee(cap,size) if not orders and side<0 else 0.
        if balance<reserve:
            continue
        orders.append((j+1,qty,price,cost))
        if len(orders)==2:
            break
        cash = balance
        side = -side
    return orders
