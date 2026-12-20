# 离线检查：python Stragety/Impulse/Impulse_v96_reconcile.py。无实盘，见 V96.md。
# V81指数长窗跌超4%高波动五股持12日，否则短窗涨超2.5%滞后动量五股持3日。V92既有申报按回报重放。
# 仅核验T+1、分股预算、先卖后买、撤单确认、重复与乱序成交。无新增选股规则。
import json
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from order_guard import start,prepare,report,reconcile,active
from validation_core import check_lock

OUT = ROOT/"v96"


def exercise(state,a,serial):
    key = str(serial)
    args = (key,a.code,int(a.side),int(a.submit),float(a.limit))
    assert prepare(state,*args)
    assert not prepare(state,*args)
    qty = int(abs(a.qty))
    kind = "filled" if qty==a.submit else "canceled"
    if kind=="canceled":
        report(state,key,"cancel_requested")
        if serial%3==0:
            report(state,key,"cancel_failed")
            assert key in active(state)
            report(state,key,"cancel_requested")
    if serial%2:
        report(state,key,kind,qty)
        if qty:
            assert key in active(state)
    if qty:
        trade = ("trade",qty,key,float(a.price),float(a.fee))
        report(state,key,*trade)
        report(state,key,*trade)
    if not serial%2:
        assert key in active(state)
        report(state,key,kind,qty)
    report(state,key,kind,qty)
    assert key not in active(state) and abs(state["cash"]-a.cash)<1e-5


def run(m,targets,x):
    folder = ROOT/"v92"/x.pool/x.key
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str},parse_dates=["date"])
    daily = pd.read_csv(folder/"daily.csv",index_col=0,parse_dates=True)
    groups = {d:list(g.itertuples()) for d,g in orders.groupby("date")}
    assert daily.index.equals(m.days[m.days.searchsorted(str(x.year)):])
    cash = float(x.capital)
    due = {}
    pos = {}
    count = 0
    late = 0
    cancels = 0
    restarts = 0
    index = {c:j for j,c in enumerate(m.codes)}
    for day in daily.itertuples():
        i = m.days.get_loc(day.Index)
        due[i+x.lag] = sum(m.div[i,index[c]]*q for c,q in pos.items())
        cash += due.pop(i,0.)
        opening = {c:int(q*m.split[i,index[c]]+1e-8) for c,q in pos.items()}
        expected = opening.copy()
        batch = groups.get(day.Index,[])
        if batch:
            state = start(str(day.Index.date()),float(cash),opening,targets[day.Index],bool(x.stress))
            for a in batch:
                count += 1
                exercise(state,a,count)
                if count%7==0:
                    state = json.loads(json.dumps(state))
                    restarts += 1
                late += int(count%2 and a.qty!=0)
                cancels += int(abs(a.qty)<a.submit)
                cash -= a.qty*a.price+a.fee
                expected[a.code] = expected.get(a.code,0)+int(a.qty)
                if not expected[a.code]:
                    del expected[a.code]
            sellable = {c:q for c,q in expected.items() if c in opening}
            assert reconcile(state,float(day.cash),expected,sellable,[])
        pos = expected
        assert abs(cash-day.cash)<1e-5 and abs(sum(due.values())-day.due)<1e-5
        equity = cash+sum(due.values())+sum(q*m.close[i,index[c]] for c,q in pos.items())
        assert abs(day.nav-equity)<1e-5
    assert count==x.attempts==len(orders) and cancels==x.partial+x.empty
    return dict(pool=x.pool,key=x.key,orders=count,terminal_first_trades=late,
                cancellations=cancels,serialized=restarts,days=len(daily),final=cash+sum(due.values())+
                sum(q*m.close[-1,index[c]] for c,q in pos.items()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    table = pd.read_csv(ROOT/"v92/results.csv")
    assert len(table)==132 and not table.duplicated(["pool","key"]).any()
    rows = []
    for label in "ABCDEF":
        m = market(label)
        frame = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str,parse_dates=True)
        targets = {day:[c for c in row if c!="cash"] for day,row in zip(frame.index,frame.values)}
        for x in table[table.pool==label].itertuples():
            result = run(m,targets,x)
            assert abs(result["final"]-x.final)<1e-5
            rows.append(result)
        print(label,len(rows),flush=True)
        del m
    pd.DataFrame(rows).to_csv(OUT/"audit.csv",index=False)
