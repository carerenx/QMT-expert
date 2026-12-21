# 离线检查 python Stragety/Impulse/Impulse_v108_batch.py。无实盘入口，见 V108.md。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日，沿用V101延后5分钟。
# 先卖后买各20分钟，整批预留，每股余单等待5根。构造完成后才读取对应模拟回报。
from collections import defaultdict
from math import floor
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from paper_core import propose
from order_guard import start,report,free_cash,active

OUT = ROOT/"v108"


def run(m,stress):
    folder = ROOT/"v101"/m.pool/f"{int(stress)}_5"
    plans = pd.read_csv(ROOT/"v81"/m.pool/"base/targets.csv",index_col=0,dtype=str)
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
            for minute in range(37,80):
                quotes = {}
                for c in set(opening)|set(targets):
                    j = indices[c]
                    prev = m.bars[i,minute-1,j]
                    quotes[c] = dict(code=c,day=day,minute=minute-1,reference=float(m.reference[i,j]),
                                     close=float(prev[3]),volume=float(prev[4]))
                account,proposed = propose(account,minute,m.codes,quotes)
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
        rows.append(dict(pool=m.pool,stress=stress,day=day,attempts=attempts,batches=batches,
                         simultaneous=simultaneous,minimum=minimum,nav=nav))
    assert not history and sum(r["attempts"] for r in rows)==len(orders)
    print(m.pool,stress,len(orders),flush=True)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    rows = []
    for label in "ABCDEF":
        m = market(label)
        for stress in (False,True):
            rows.extend(run(m,stress))
        del m
    pd.DataFrame(rows).to_csv(OUT/"days.csv",index=False)
