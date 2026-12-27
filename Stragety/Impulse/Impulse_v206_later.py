# 离线演练 python Stragety/Impulse/Impulse_v206_later.py。无实盘入口，见V206.md。
# 取V205已结清的新触发，十点510300十日跌超4%高波动优先或三日涨超2.5%滞后动量，各五股。
# 单股初买上限25%，急跌半预算。第41根起买入，t−2或t−3报价，撤销提出后允许再撮合10根或0根。
# 全日按原回报时点与预算处理，未处理次日卖出。仅诊断撤单时点依赖。
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS
from journal_replay_core import quote
from main_data import ROOT
from minute_checkpoint import advance,begin
from omission_core import load
from order_guard import active,start
from rematch_core import Router

OUT = ROOT/"v206"


def replay(m,i,day,cash,names,mode,age,window,rule):
    state = start(day,float(cash),{},names,True)
    state.update(sealed=False,mode=mode,remaining=11 if mode=="dip" else 2,budget_policy="limited",
                 quote_age=age,paired=True,morning_reference=m.reference[i].tolist())
    begin(state)
    events = defaultdict(list)
    router = Router(window,early=True)
    router.begin(m,i,True,{c:m.codes.index(c) for c in names})
    while not state["finished"]:
        t = state["minute"]+1
        reports = [dict(day=day,args=args) for args in events.pop(t,[])]
        quotes = {c:quote(m,i,t,c,age=age) for c in names}
        state,orders = advance(state,m.codes,str(t),minute=t,reports=reports,quotes=quotes)
        assert not state["halt"]
        router.advance(t,events)
        for request in orders:
            router.place(t,request,rule,events)
    book,balance = router.close(cash)
    assert not events and not active(state) and not state["halt"] and abs(state["cash"]-balance)<1e-5
    assert len(book)==len(state["orders"]) and len(router.trades)==len(state["fills"])
    assert all(t<=j<=t+window and n>0 and detail==j+2 for _,c,t,j,n,p,f,detail in router.trades)
    return book,router.trades


def compare(rows,actual):
    expected = list(actual.itertuples(index=False,name=None))
    assert len(rows)==len(expected)
    for a,b in zip(rows,expected,strict=True):
        assert str(a[0].date())==b[0] and len(a)==len(b)
        for x,y in zip(a[1:],b[1:],strict=True):
            if isinstance(x,str):
                assert x==y
            else:
                assert abs(x-y)<1e-5


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    table = pd.read_csv(ROOT/"v205/batches.csv",dtype={"code":str},float_precision="round_trip")
    table = table[table.pool==pool]
    result = []
    for rule in ("strict","sell"):
        base = ROOT/"v193"/pool/rule
        orders = pd.read_csv(base/"orders.csv",dtype={"code":str})
        fills = pd.read_csv(base/"fills.csv",dtype={"code":str})
        for day,group in table[table.rule==rule].groupby("day"):
            assert len(group)==5 and group.cash.nunique()==group["mode"].nunique()==1
            names = group.code.tolist()
            assert names==inputs.ranking[day][:5]
            i = m.days.get_loc(day)
            mode = group["mode"].iloc[0]
            for age in (2,3):
                for window in (10,0):
                    book,trades = replay(m,i,day,group.cash.iloc[0],names,mode,age,window,rule)
                    if age==2 and window==10:
                        compare(book,orders[orders.date==day])
                        compare(trades,fills[fills.date==day])
                    for obs in group.itertuples():
                        c = obs.code
                        legs = [x for x in trades if x[1]==c]
                        requests = [r for r in book if r[2]==c]
                        minute = sum(x[4] for x in legs if x[3]==41)
                        assert minute==(obs.base_fill if age==2 else obs.both_fill)
                        first = legs[0] if legs else None
                        via = "miss"
                        if first:
                            via = "first" if first[3]==41 else "late" if first[2]==41 else "retry" if requests[0][1]==41 else "later_start"
                        result.append(dict(pool=pool,rule=rule,day=day,mode=mode,code=c,age=age,window=window,
                                           lost=obs.base_fill>0 and obs.both_fill==0,cash=obs.cash,via=via,
                                           orders=len(requests),legs=len(legs),initial=minute,
                                           start=first[2] if first else 0,when=first[3] if first else 0,
                                           price=first[5] if first else np.nan,qty=sum(x[4] for x in legs),
                                           fees=sum(x[6] for x in legs),gross=sum(x[4]*x[5] for x in legs)))
    return result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        frame = pd.DataFrame([row for rows in workers.map(run,POOLS) for row in rows])
    assert len(frame)==10800 and not frame.duplicated(["pool","rule","day","code","age","window"]).any()
    frame.to_csv(OUT/"routes.csv",index=False)
    print(pd.crosstab([frame.pool,frame.rule,frame.age,frame.window],frame.via))
