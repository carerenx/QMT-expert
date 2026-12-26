# 离线复核 python Stragety/Impulse/check_rematch136.py。按实际模拟成交时序重建资金与持仓，见 V136.md。
from math import floor
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock

OUT = ROOT/"v136"


def check(m,x,root=OUT,baseline=0,source=OUT,base_pool=None):
    folder = root/x.flat_rule/str(x.window)/x.pool/x.key
    ledger = pd.read_csv(folder/"daily.csv",index_col="day")
    fills = pd.read_csv(folder/"fills.csv",dtype={"code":str})
    assert len(ledger)==1355 and ledger.index.equals(m.days[m.days.year>=2021].strftime("%Y-%m-%d"))
    assert not fills.duplicated(["date","code","minute"]).any()
    assert (fills.minute-fills.start).between(0,x.window).all() and (fills.detail==fills.minute+2).all()
    assert fills.date.is_monotonic_increasing
    trades = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    idx = {c:j for j,c in enumerate(m.codes)}
    cash = 30000.
    low = cash
    pos = {}
    due = {}
    for d,row in ledger.iterrows():
        i = m.days.get_loc(d)
        due[i+5] = sum(n*m.div[i,idx[c]] for c,n in pos.items())
        cash += due.pop(i,0.)
        pos = {c:floor(n*m.split[i,idx[c]]+1e-8) for c,n in pos.items()}
        available = dict(pos)
        prev = 0
        for t in trades.pop(d,[]):
            assert prev<=t.minute and t.fee>=0
            prev = t.minute
            if t.qty<0:
                available[t.code] += t.qty
                assert available[t.code]>=0
            pos[t.code] = pos.get(t.code,0)+t.qty
            if not pos[t.code]:
                del pos[t.code]
            cash -= t.qty*t.price+t.fee
            low = min(cash,low)
            assert cash>=-1e-5 and len(pos)<=5
        assert abs(cash-row.cash)<1e-5 and abs(sum(due.values())-row.due)<1e-5
        assert abs(sum(n*m.close[i,idx[c]] for c,n in pos.items())+cash+row.due-row.nav)<1e-5
    assert not trades and abs(fills.fee.sum()-x.fees)<1e-5
    base = pd.read_csv(source/x.flat_rule/str(baseline)/(base_pool or x.pool)/x.key/"daily.csv",index_col="day")
    ratio = ledger.nav/base.nav
    change = ratio/ratio.shift(fill_value=1.)-1
    assert abs(ratio.iloc[-1]-1-x.relative)<1e-8
    return dict(pool=x.pool,key=x.key,rule=x.flat_rule,window=x.window,low=low,executions=len(fills),
                min_change=change.min(),min_day=change.idxmin(),skipped=int(ledger.skipped.sum()),
                skipped_clear=int((ledger.skipped & ledger.stranded.eq(0)).sum()))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    table = pd.read_csv(OUT/"results.csv")
    assert len(table)==72 and not table.duplicated(["pool","key","flat_rule","window"]).any()
    rows = []
    for label in "ABCDEF":
        m = market(label)
        assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
        for x in table[table.pool==label].itertuples():
            rows.append(check(m,x))
        print(label,flush=True)
    audit = pd.DataFrame(rows)
    audit.to_csv(OUT/"audit.csv",index=False)
    print(audit.groupby(["rule","key","window"]).agg(dict(low="min",executions="sum",skipped_clear="sum")))
