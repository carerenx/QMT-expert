# 离线复核 python Stragety/Impulse/cases140.py。还原V139半仓每次急跌当天的原开盘，见 V140.md。
from math import floor
import pandas as pd
from main_data import ROOT
from breadth_core import market
from validation_core import check_lock
from event_core import schedule
from delayed_core import session,DELAYS
from exit_core import separate
from rematch_core import Router
from shortage_core import Shortage

OUT = ROOT/"v140"


def isolate(m,x,labels):
    folder = ROOT/"v139/half"/x.flat_rule/str(x.window)/m.pool/x.key
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    assert list(daily.index)==list(labels)
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    dates = {d:list(g.itertuples()) for d,g in orders.groupby("date")}
    idx = {c:j for j,c in enumerate(m.codes)}
    pos = {}
    pending = {}
    cash = 30000.
    result = []
    for d,row in daily.iterrows():
        i = m.days.get_loc(d)
        pending[i+5] = sum(n*m.div[i,idx[c]] for c,n in pos.items())
        cash += pending.pop(i,0.)
        pos = {c:floor(n*m.split[i,idx[c]]+1e-8) for c,n in pos.items()}
        if labels[d]["mode"]=="dip" and labels[d]["event"]==d:
            goals = list(labels[d]["targets"])
            for allocator in (None,Shortage(m.codes,None)):
                account,book,_,_ = session(m,i,pos,goals,cash,x.stress,DELAYS["long"],idx,separate,
                                            lambda names:not names,flat_rule=x.flat_rule,
                                            router=Router(x.window,early=True),exposure=.5,shortage=allocator)
                missing = len(set(goals)-set(account["positions"]))
                if allocator is None:
                    assert missing==row.missing and abs(account["cash"]-row.cash)<1e-5
                    original = dates.get(d,[])
                    assert len(original)==len(book)
                    for a,b in zip(original,book,strict=True):
                        assert (a.code,a.minute,a.qty,a.submit)==(b[2],b[1],b[6],b[4])
                        assert abs(a.cash-b[9])<1e-5
                else:
                    log = allocator.log
                    result.append(dict(pool=m.pool,key=x.key,rule=x.flat_rule,window=x.window,day=d,
                                       before=row.missing,after=missing,shortage=bool(log),
                                       cost=sum(a["required"] for a in log) if log else None,
                                       budget=sum(a["slot"] for a in log) if log else None,
                                       selected=" ".join(a["code"] for a in log if a["assigned"]>0)))
        for trade in dates.get(d,[]):
            pos[trade.code] = pos.get(trade.code,0)+trade.qty
            if pos[trade.code]==0:
                del pos[trade.code]
            cash -= trade.qty*trade.price+trade.fee
        assert abs(cash-row.cash)<1e-5
        assert abs(cash+sum(pending.values())+sum(n*m.close[i,idx[c]] for c,n in pos.items())-row.nav)<1e-5
    assert len(result)==23
    return result


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    base = pd.read_csv(ROOT/"v139/results.csv").query("arm=='half'")
    rows = []
    for label in "ABCDEF":
        m = market(label)
        labels = schedule(m)
        for x in base[base.pool==label].itertuples():
            rows.extend(isolate(m,x,labels))
        print(label,len(rows),flush=True)
    cases = pd.DataFrame(rows)
    assert len(cases)==1104 and cases.loc[~cases.shortage,"before"].equals(cases.loc[~cases.shortage,"after"])
    cases.to_csv(OUT/"cases.csv",index=False)
    print(cases[cases.shortage].groupby(["pool","key"]).agg(dict(before="sum",after="sum",day="size")))
