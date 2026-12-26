# 离线事件复核 python Stragety/Impulse/cases137.py。固定V136原开盘逐日隔离终态到达，见 V137.md。
from math import floor
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from delayed_core import session,DELAYS
from exit_core import separate
from rematch_core import Router

OUT = ROOT/"v137"


def cases(m,x,plans):
    folder = ROOT/"v136"/x.flat_rule/str(x.window)/m.pool/x.key
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    assert daily.index.equals(plans.index)
    selected = daily.index[daily.skipped & daily.stranded.eq(0)]
    if not len(selected):
        return []
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    days = {d:list(g.itertuples()) for d,g in orders.groupby("date")}
    idx = {c:j for j,c in enumerate(m.codes)}
    pos = {}
    paid = {}
    cash = 30000.
    result = []
    for day,row in daily.iterrows():
        i = m.days.get_loc(day)
        paid[i+5] = sum(n*m.div[i,idx[c]] for c,n in pos.items())
        cash += paid.pop(i,0.)
        pos = {c:floor(n*m.split[i,idx[c]]+1e-8) for c,n in pos.items()}
        if day in selected:
            targets = [c for c in plans.loc[day] if c!="cash"]
            for early in (False,True):
                account,book,_,skipped = session(m,i,pos,targets,cash,x.stress,DELAYS["long"],idx,
                                                separate,lambda names:not names,flat_rule=x.flat_rule,
                                                router=Router(x.window,early))
                missing = len(set(targets)-set(account["positions"]))
                if not early:
                    assert skipped and missing==row.missing and abs(row.cash-account["cash"])<1e-5
                    actual = pd.DataFrame(book,columns=orders.columns)
                    actual.date = actual.date.dt.strftime("%Y-%m-%d")
                    pd.testing.assert_frame_equal(actual,orders[orders.date==day].reset_index(drop=True),
                                                  check_dtype=False,rtol=1e-12,atol=1e-6)
                else:
                    result.append(dict(pool=m.pool,key=x.key,rule=x.flat_rule,window=x.window,
                                       day=day,old=row.missing,new=missing,skipped=skipped,
                                       new_buys=sum(a[6]>0 for a in book)))
        for t in days.get(day,[]):
            pos[t.code] = pos.get(t.code,0)+t.qty
            if not pos[t.code]:
                del pos[t.code]
            cash -= t.qty*t.price+t.fee
        assert abs(cash-row.cash)<1e-5
        assert abs(sum(n*m.close[i,idx[c]] for c,n in pos.items())+cash+sum(paid.values())-row.nav)<1e-5
    return result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    base = pd.read_csv(ROOT/"v136/results.csv").query("window>0")
    rows = []
    for label in "ABCDEF":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        plans = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
        assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021].strftime("%Y-%m-%d"))
        for x in base[base.pool==label].itertuples():
            rows.extend(cases(m,x,plans))
    table = pd.DataFrame(rows)
    assert len(table)==pd.read_csv(ROOT/"v136/audit.csv").skipped_clear.sum()
    table.to_csv(OUT/"cases.csv",index=False)
    print(table.to_string(index=False))
