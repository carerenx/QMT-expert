# 离线核对 python Stragety/Impulse/check_recovery157.py。逐日核实第四日的旧仓、现金及追加成交，见 V157.md。
from math import floor
import numpy as np
import pandas as pd
from main_data import ROOT
from selection_core import market_cache

OUT = ROOT/"v157"


def audit(row,table,cache,days):
    path = OUT/"strict/10"/row.pool/row.key
    fills = pd.read_csv(path/"fills.csv",dtype={"code":str})
    ledger = pd.read_csv(path/"daily.csv",index_col="day")
    plans = pd.read_csv(OUT/(row.pool+"_targets.csv"),dtype=str,index_col=0)
    assert plans.index.equals(ledger.index)
    batches = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    chosen = {}
    if row.rule in ("fixed","confirmed"):
        chosen = {item.refill:item for item in table.itertuples() if item.confirmed or row.rule=="fixed"}
    assert len(chosen)==row.added
    pos = {}
    cash = 30000.
    due = {}
    results = []
    for info in ledger.itertuples():
        day = info.Index
        i = days.get_loc(day)
        due[i+5] = sum(n*cache[c]["div"][i] for c,n in pos.items())
        cash += due.pop(i,0.)
        pos = {c:floor(n*cache[c]["split"][i]+1e-8) for c,n in pos.items()}
        targets = set(plans.loc[day])-{"cash"}
        opening = pos.copy()
        before = cash
        orders = batches.pop(day,[])
        eligible = day in chosen and set(opening)<=targets
        cost = {}
        for fill in orders:
            c = fill.code
            paid = fill.qty*fill.price+fill.fee
            if fill.qty>0:
                assert c in targets and (c not in opening or eligible)
                cost[c] = cost.get(c,0.)+paid
            else:
                assert c in opening and c not in targets and not eligible
            pos[c] = pos.get(c,0)+fill.qty
            cash -= paid
            assert pos[c]>=0 and cash>=-1e-5
            if not pos[c]:
                del pos[c]
        assert abs(cash-info.cash)<1e-5 and abs(sum(due.values())-info.due)<1e-5
        nav = cash+info.due+sum(n*cache[c]["close"][i] for c,n in pos.items())
        assert abs(nav-info.nav)<1e-5
        if day not in chosen:
            continue
        event = chosen.pop(day)
        if eligible:
            mark = 39 if row.stress else 36
            value = {c:opening.get(c,0)*cache[c]["bars"][i,mark,3] for c in targets}
            target = (sum(value.values())+before)*.2
            gaps = {c:max(0.,target-value[c]) for c in targets}
            total = sum(gaps.values())
            for c,amount in cost.items():
                assert amount<=gaps[c]+1e-5 and amount*total<=before*gaps[c]+.01
            assert abs(before-cash-sum(cost.values()))<1e-5
        held = set(cost)&set(opening)
        results.append(dict(pool=row.pool,key=row.key,day=event.day,refill=day,confirmed=event.confirmed,
                            eligible=eligible,held=len(held),new=len(cost)-len(held),
                            additional=sum(cost[c] for c in held),spent=sum(cost.values()),
                            before=before,after=cash,weight=1-(cash+info.due)/nav))
    assert not batches and not chosen
    return results


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    members = pd.read_csv(OUT/"members.csv",dtype=str)
    codes = set(members.stack().dropna())
    assert len(codes)==400
    dest = OUT/"check"
    dest.mkdir(exist_ok=True)
    cache,days = market_cache(codes,dest)
    assert len(cache)==401 and len(days)==1437
    rows = pd.read_csv(OUT/"results.csv")
    assert len(rows)==40 and not rows.duplicated(["pool","key"]).any()
    output = []
    original = pd.read_csv(OUT/"original_decisions.csv")
    for item in rows.itertuples():
        events = pd.read_csv(OUT/(item.universe+"_decisions.csv"))
        pd.testing.assert_frame_equal(events,original)
        output.extend(audit(item,events,cache,days))
    summary = pd.DataFrame(output)
    assert len(summary)==rows.added.sum() and np.isfinite(summary.spent).all()
    summary.to_csv(OUT/"refills.csv",index=False)
    print("paths",len(rows),"scheduled",len(summary),"actual additions",(summary.held>0).sum())
