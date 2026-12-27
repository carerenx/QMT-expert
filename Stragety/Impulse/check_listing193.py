# 离线逐分钟复核 python Stragety/Impulse/check_listing193.py。须先运行V193，见V193.md。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,load

OUT = ROOT/"v193"
CUT = "2022-08-18"
NEXT = "2022-08-19"


def read(base):
    return {key:pd.read_csv(base/(key+".csv"),dtype={"code":str},keep_default_na=False)
            for key in ("daily","minutes","orders","fills")}


def match(old,new,affected):
    for key,df in old.items():
        date = "date" if "date" in df else "day"
        limit = CUT if affected else "9999"
        pd.testing.assert_frame_equal(df[df[date]<limit],new[key][new[key][date]<limit],
                                      check_dtype=False,rtol=0,atol=1e-7)
    cols = ["day","mode","left","picks","positive","decide","refill","exposure"]
    pd.testing.assert_frame_equal(old["minutes"][cols],new["minutes"][cols])
    assert len(old["daily"])==len(new["daily"])==1353
    if affected:
        assert new["daily"].set_index("day").loc[[CUT,NEXT],"stranded"].tolist()==[1,0]
        def sales(d):
            f = d["fills"]
            return f[(f.code=="600570")&f.date.isin([CUT,NEXT])].groupby("date").qty.sum()
        before = sales(old)
        after = sales(new)
        assert list(before.index)==[CUT] and list(after.index)==[CUT,NEXT]
        assert before.sum()==after.sum() and after.loc[CUT]*3==after.loc[NEXT]*10
        assert after.loc[CUT]<0 and after.loc[CUT]%100==0


def measure(inputs,dest,data):
    m = inputs.market
    targets = inputs.experiment[0].iloc[2:].copy()
    targets.index = targets.index.strftime("%Y-%m-%d")
    grid = inputs.grid[2:]
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,grid,dest,targets,CASH)
    nav = np.r_[CASH,arrays["nav"]]
    np.testing.assert_allclose(nav[241::241],data["daily"].nav,rtol=0,atol=1e-6)
    years = (m.days[-1]-m.days[m.days.get_loc("2021-01-04")-1]).days/365.25
    trades = data["fills"]
    stats = dict(nav=nav[-1],annual=(nav[-1]/CASH)**(1/years)-1,minute_dd=drawdown(nav)[3],
                 close_dd=drawdown(np.r_[CASH,ledger.close])[3],peak=(arrays["largest"]/arrays["nav"]).max(),
                 fees=trades.fee.sum(),gross=(trades.qty.abs()*trades.price).sum(),
                 orders=len(data["orders"]),fills=len(trades),stranded=int(data["daily"].stranded.sum()))
    return stats


def compare(pool):
    inputs = load(pool,OUT)
    rows = []
    years = []
    changes = []
    for rule in ("strict","sell"):
        dest = OUT/pool/rule
        ref = ROOT/"v177"/pool/rule
        old = read(ref)
        new = read(dest)
        affected = pool not in ("E","F")
        match(old,new,affected)
        labels = dict(pool=pool,rule=rule)
        base = measure(inputs,ref,old)
        verified = measure(inputs,dest,new)
        keys = ["date","minute","code","side"]
        values = ["submit","qty","limit"]
        orders = old["orders"][keys+values].merge(new["orders"][keys+values],on=keys,how="outer",
                         suffixes=("_old","_new"),validate="one_to_one")
        diff = orders.loc[np.logical_or.reduce([orders[c+"_old"]!=orders[c+"_new"] for c in values])]
        changes.append(diff.assign(**labels))
        later = diff[diff.date>NEXT]
        daily = old["daily"][["day","nav"]].merge(new["daily"][["day","nav"]],on="day",validate="one_to_one")
        assert len(daily)==1353
        delta = daily.set_index("day").nav_y-daily.set_index("day").nav_x
        sales = [d["fills"].loc[d["fills"].date.isin([CUT,NEXT])&(d["fills"].code=="600570")] for d in (old,new)]
        gross = [-sum(s.qty*s.price) for s in sales]
        added_fee = sales[1].fee.sum()-sales[0].fee.sum()
        assert abs(gross[1]-gross[0]-added_fee-delta[NEXT])<1e-6
        rows.append(dict(**labels,**{"old_"+k:v for k,v in base.items()},**verified,change=delta.iloc[-1],
                         next_delta=delta[NEXT],fee_delta=added_fee,changed=len(diff),later=len(later),
                         first=later.date.min() if len(later) else ""))
        prior = np.array([CASH,CASH])
        for year,g in daily.groupby(daily.day.str[:4]):
            final = g[["nav_x","nav_y"]].iloc[-1].to_numpy(dtype=float)
            ret = final/prior-1
            years.append(dict(**labels,year=year,old=ret[0],verified=ret[1],change=final[1]-final[0]))
            prior = final
    return rows,years,pd.concat(changes)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        results = list(workers.map(compare,POOLS))
    table = pd.DataFrame([r for group,_,_ in results for r in group])
    table.to_csv(OUT/"summary.csv",index=False)
    pd.DataFrame([r for _,group,_ in results for r in group]).to_csv(OUT/"years.csv",index=False)
    pd.concat([group for _,_,group in results],ignore_index=True).to_csv(OUT/"orders_changed.csv",index=False)
    print(table[["pool","rule","change","next_delta","later","first","annual","minute_dd"]].to_string(index=False))
