"""Historical two-channel fixtures and account feedback. See V177.md. No transport."""
from copy import deepcopy
from math import floor
from listing_core import release
import pandas as pd
from order_guard import refill_day
from order_journal import apply,initialize
from paper_session_core import session
from recovery_checkpoint import exposure


def bar_at(m,i):
    turnover = m.amount.iloc[i].to_list()
    return dict(day=str(m.days[i].date()),minute=240,codes=m.codes,close=m.close[i].tolist(),
                reference=m.reference[i].tolist(),turnover=turnover,upper=turnover.copy())


def quotes_at(m,i):
    stamp = str(m.days[i].date())+"T10:00:00+08:00"
    q = dict(time=stamp,codes=m.codes,complete=True,bar_times=[stamp]*len(m.codes),
             close=m.bars[i,30,:,3].tolist(),reference=m.reference[i].tolist(),volume=m.bars[i,30,:,4].tolist())
    return dict(minute=q,five=deepcopy(q))


def clock_evidence(m,start):
    eligible = m.days.get_loc("2021-01-04")
    begin = max(start-40,eligible)
    assert begin>=20 and start>=begin
    dates = m.days[begin-20:start].strftime("%Y-%m-%d").tolist()
    warmup = [bar_at(m,i) for i in range(begin-20,begin)]
    sessions = []
    for i in range(begin,start):
        bar = bar_at(m,i)
        sessions.append(dict(quotes=quotes_at(m,i),bars=dict(minute=bar,five=deepcopy(bar))))
    return dict(dates=dates,warmup=warmup,sessions=sessions)


def simulate(path,m,rule,first,capital=50000,*,through=None,recover=False,listing_policy="verified",quote_age=2,
             rest_minutes=10,router_factory=None):
    """Use legacy only for reproducing the historical comparison, see V193.md."""
    index = {c:j for j,c in enumerate(m.codes)}
    cash = float(capital)
    start = m.days.get_loc(first)
    assert start>=20 and rule in ("strict","sell")
    calendar = m.days[start-1:].strftime("%Y-%m-%d").tolist()
    seed = [bar_at(m,i) for i in range(start-20,start)]
    clock = clock_evidence(m,start) if recover else None
    initialize(path,calendar=calendar,universe=m.codes,budget_policy="limited",stepped=True,clock_inputs=clock,quote_age=quote_age,
               day=calendar[0],cash=cash,positions={},targets=[],stress=True,paired_history=seed,listing_policy=listing_policy)
    pending = {}
    pos = {}
    due = {}
    ledger = []
    log = []
    trades = []
    batches = []
    end = len(m.days) if through is None else m.days.get_loc(through)+1
    assert end>start
    for i in range(start,end):
        day = str(m.days[i].date())
        last = str(m.days[i-1].date())
        actions = {}
        pending = {c:item for c,item in pending.items() if day<item[0]}
        for c,n in pos.items():
            j = index[c]
            net = float(m.div[i,j])
            split = float(m.split[i,j])
            if net or split!=1:
                pay = str(m.days[i+5].date()) if net else day
                actions[c] = dict(day=day,net=net,split=split,pay=pay)
                due[pay] = due.get(pay,0.)+n*net
                pos[c] = floor(n*split+1e-8)
                if split!=1 and listing_policy=="verified":
                    first_sale,added = release(c,day,split,n,calendar)
                    assert c not in pending and n+added==pos[c]
                    if first_sale>day:
                        pending[c] = (first_sale,added)
        cash += due.pop(day,0.)
        available = {c:n-pending.get(c,(None,0))[1] for c,n in pos.items()}
        assert set(pending)<=set(pos) and all(q>=0 for q in available.values())
        sellable = {c:q for c,q in available.items() if q}
        account = dict(day=day,cash=cash,positions=pos,sellable=sellable.copy(),open_keys=[])
        result = apply(path,last,"roll",account=account,actions=actions,quotes=quotes_at(m,i))
        opened = result["state"]
        targets = set(opened["targets"])
        if recover:
            counts_left = opened["clock_record"]["initial"]
            assert opened["standby"]==max(0,counts_left-(i-start+1))
            if i-start<counts_left:
                assert not targets and not pos and not due and cash==capital
        assert opened["sellable"]==sellable and opened["listing_policy"]==listing_policy
        assert opened.get("quote_age",2)==quote_age
        options = {} if router_factory is None else {"router_factory": router_factory}
        state,orders,fills,counts = session(path,m,i,opened,index,rule,rest_minutes=rest_minutes,**options)
        batches.extend(orders)
        trades.extend(fills)
        for stamp,c,t,when,qty,price,fee,detail in fills:
            assert stamp==m.days[i] and t<=when<=t+10 and detail==when+2
            pos[c] = pos.get(c,0)+qty
            cash -= qty*price+fee
            assert cash>=-1e-5 and pos[c]>=0
            if qty<0:
                sellable[c] += qty
                assert sellable[c]>=0
                if not sellable[c]:
                    del sellable[c]
            if not pos[c]:
                del pos[c]
        counts.update(refill=int(refill_day(state)),positive=0,decide=0,close_repeat=0,exposure=exposure(state))
        bar = bar_at(m,i)
        snapshot = dict(cash=cash,positions=pos,sellable=sellable,open_keys=[],bars=dict(minute=bar,five=deepcopy(bar)))
        record = apply(path,day,"seal",**snapshot)
        sealed = record["state"]
        assert record["matched"] and not record["unsettled"] and sealed["sealed"] and not sealed["halt"]
        assert abs(sum(sealed["claims"].values())-sum(due.values()))<1e-5
        assert len(sealed["paired"])==20 and sealed["paired"][:-1]==opened["paired"][1:]
        if state["mode"]=="dip" and state["remaining"]>=9:
            assert apply(path,day,"seal",**snapshot)==record
            data = sealed["recovery"]
            assert data["anchor"]==data["second_anchor"]
            assert len(data["closes"])==12-state["remaining"]
            assert ("confirmed" in data)==(state["remaining"]==9)
            counts.update(close_repeat=1,positive=int(data.get("confirmed",False)),decide=int(state["remaining"]==9))
        missing = len(targets-set(pos))
        stranded = len(set(pos)-targets)
        value = sum(n*m.close[i,index[c]] for c,n in pos.items())
        ledger.append(dict(day=day,cash=cash,due=sum(due.values()),nav=value+cash+sum(due.values()),
                           targets=len(targets),missing=missing,stranded=stranded,blocked=bool(missing and stranded),
                           waiting=state["waiting"],skipped=state["skipped"]))
        if recover:
            counts.update(initial=counts_left,standby=opened["standby"])
        log.append(dict(day=day,pool=m.pool,flat_rule=rule,orders=len(orders),fills=len(fills),
                        mode=state["mode"],left=state["remaining"],picks=" ".join(state["targets"]),
                        fees=sum(v[6] for v in fills),**counts))
    return dict(orders=pd.DataFrame(batches,columns="date minute code side submit limit qty price fee cash".split()),
                fills=pd.DataFrame(trades,columns="date code start minute qty price fee detail".split()),
                daily=pd.DataFrame(ledger),minutes=pd.DataFrame(log))
