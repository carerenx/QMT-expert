"""Independent trade ledger checks and stress tests for main-board research."""
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
from main_data import primary
from portfolio_core import Signals, market, replay, exit_inputs, manage, leaders, STUDY


def check_lock(path):
    config = json.loads(path.read_text())
    for name,digest in config["sha256"].items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest,name
    return config


def verify(m,folder,plan,minute=30,year="2021",until=None,capital=100000.,rate=.02,extra=0.,delay=0,adverse=False):
    book = pd.read_csv(folder/"book.csv",dtype={"code":str},parse_dates=["date"])
    assert book.code.map(primary).all()
    assert not book.duplicated(["date","code","minute"]).any()
    groups = dict(list(book.groupby("date")))
    nav = pd.read_csv(folder/"nav.csv",index_col=0,parse_dates=True).nav
    stop = len(m.days) if not until else m.days.searchsorted(str(until))
    days = m.days[m.days.searchsorted(str(year)):stop]
    assert days.equals(nav.index) and book.date.isin(days).all()
    portfolio = np.zeros(len(m.codes),dtype=int)
    cash = capital
    values = []
    for date in days:
        i = m.days.get_loc(date)
        target = set(plan[i]) - {-1}
        assert 0 not in target
        cash += portfolio@m.div[i]
        portfolio = np.floor(portfolio*m.split[i]+1e-8).astype(int)
        overnight = portfolio.copy()
        sell = bool(set(np.flatnonzero(overnight))-target)
        if date in groups:
            for order in groups[date].itertuples():
                j = m.codes.index(order.code)
                t = int(order.minute)
                qty = int(order.qty)
                start = minute+delay+(2 if qty<0 else (22 if sell else 3))
                assert start<=t<start+20
                assert 0<abs(qty)<=order.submit
                if qty<0:
                    assert j not in target and order.submit<=portfolio[j]
                    assert qty%100==0 or -qty==portfolio[j]
                else:
                    assert j in target and not overnight[j] and not set(np.flatnonzero(portfolio))-target
                    assert qty%100==order.submit%100==0
                prev = m.bars[i,t-1,j]
                bar = m.bars[i,t,j]
                assert order.submit<=prev[4]*rate and abs(qty)<=bar[4]*rate and bar[5]>0
                assert bar[1]!=bar[2] or abs(bar[3]/m.reference[i,j]-1)<=.045
                assert bar[2]-.011<=bar[5]/bar[4]<=bar[1]+.011
                price = np.clip(bar[5]/bar[4],bar[2],bar[1])
                if adverse:
                    price = bar[1 if qty>0 else 2]
                assert abs(price-order.price)<1e-7
                if qty>0:
                    assert price<=min(prev[3]*1.01,m.reference[i,j]*1.095)+1e-8
                else:
                    assert price>=max(prev[3]*.99,m.reference[i,j]*.905)-1e-8
                amount = abs(qty)*price
                tax = 0. if qty>0 else (.001 if date<pd.Timestamp("2023-08-28") else .0005)
                fee = max(5,.0003*amount)+amount*(.00052+tax+extra)
                assert abs(order.fee-fee)<1e-6
                cash -= qty*price+fee
                portfolio[j] += qty
                assert abs(cash-order.cash)<1e-5 and cash>=-1e-5 and portfolio[j]>=0
        assert np.count_nonzero(portfolio)<=plan.shape[1]
        values.append(cash+portfolio@m.close[i])
    np.testing.assert_allclose(values,nav,rtol=0,atol=.00001)
    return dict(symbols=book.code.nunique(),fees=book.fee.sum(),partial=int((book.qty.abs()<book.submit).sum()))


def frozen76(f):
    return manage(leaders(f.mask,f.ret[10]),*exit_inputs(f),8,12,0)


def evaluate(m,builder,folder):
    rows = []
    plan = builder(Signals(m))
    for label,params in [
        ("normal",{}),("stress",dict(delay=3,rate=.01,extra=.001,adverse=True)),
        ("early",dict(until="2024")),("late",dict(year="2024")),
        ("larger",dict(capital=500000.)),("delay",dict(delay=5)),
        ("adverse",dict(adverse=True))]:
        out = folder/label
        result = replay(m,plan,save=out,**params)
        checked = verify(m,out,plan,**params)
        rows.append(dict(test=label,**result,**checked))
    for minute in (25,29,31,35):
        variant = builder(Signals(m,minute))
        rows.append(dict(test="minute"+str(minute),**replay(m,variant,minute)))
    result = pd.DataFrame(rows)
    result.to_csv(folder/"summary.csv",index=False)
    print(m.pool,result[["test","cagr","dd","fills"]].round(4).to_string(index=False),flush=True)
    return result


if __name__=="__main__":
    folder = STUDY.parent/"v76"
    lock = check_lock(folder/"freeze.json")
    assert lock["key"]=="8_12_0"
    for pool in ("C","A","B"):
        evaluate(market(pool),frozen76,folder/pool)
