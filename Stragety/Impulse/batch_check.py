"""Independent minute intent checks shared by V108 and V109."""
from collections import defaultdict
from math import floor
import pandas as pd
from main_data import ROOT
from paper_core import propose
from order_guard import start,report,free_cash,active




def replay_batches(m,stress,folder,age,exit_minutes=20,plan_path=None):
    source = ROOT/"v81"/m.pool/"base/targets.csv" if plan_path is None else plan_path
    plans = pd.read_csv(source,index_col=0,dtype=str)
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    assert plans.index.equals(daily.index) and len(daily)==1355
    history = {k:list(g.itertuples()) for k,g in orders.groupby(["date","minute"])}
    positions = {}
    cash = 100000.
    pending = defaultdict(float)
    indices = {c:j for j,c in enumerate(m.codes)}
    rows = []
    for day,row in plans.iterrows():
        i = m.days.get_loc(day)
        pending[i+5] = sum(n*m.div[i,indices[c]] for c,n in positions.items())
        cash += pending.pop(i,0.)
        opening = {c:floor(n*m.split[i,indices[c]]+1e-8) for c,n in positions.items()}
        targets = [c for c in row if c!="cash"]
        account = start(day,float(cash),opening,targets,stress)
        minimum = float(cash)
        batches = 0
        simultaneous = 0
        attempts = 0
        if set(opening)!=set(targets):
            for minute in range(37,100 if exit_minutes==60 and not targets else 80):
                quotes = {}
                for c in set(opening)|set(targets):
                    j = indices[c]
                    prev = m.bars[i,minute-age,j]
                    quotes[c] = dict(code=c,day=day,minute=minute-age,reference=float(m.reference[i,j]),
                                     close=float(prev[3]),volume=float(prev[4]))
                account,proposed = propose(account,minute,m.codes,quotes,age,exit_minutes)
                minimum = min(minimum,free_cash(account))
                expected = history.pop((day,minute),[])
                assert len(expected)==len(proposed),(m.pool,day,minute,expected,proposed)
                for request,x in zip(proposed,expected):
                    assert request[1:]==(x.code,x.side,x.submit,x.limit),(day,minute,request,x)
                if proposed:
                    batches += 1
                    simultaneous += int(len(proposed)>1)
                    attempts += len(proposed)
                for request,x in zip(proposed,expected):
                    key = request[0]
                    qty = abs(x.qty)
                    report(account,key,"filled" if qty==x.submit else "canceled",qty)
                    if qty:
                        report(account,key,"trade",qty,key,x.price,x.fee)
                    assert abs(account["cash"]-x.cash)<1e-5
        assert not active(account)
        cash = account["cash"]
        positions = account["positions"]
        nav = cash+sum(pending.values())+sum(n*m.close[i,indices[c]] for c,n in positions.items())
        assert abs(nav-daily.loc[day,"nav"])<1e-5 and abs(cash-daily.loc[day,"cash"])<1e-5
        rows.append(dict(pool=m.pool,age=age,stress=stress,day=day,attempts=attempts,batches=batches,
                         simultaneous=simultaneous,minimum=minimum,nav=nav))
    assert not history and sum(r["attempts"] for r in rows)==len(orders)
    print(m.pool,stress,len(orders),flush=True)
    return rows
