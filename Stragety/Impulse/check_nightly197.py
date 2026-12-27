# 离线复核 python Stragety/Impulse/check_nightly197.py。核对周内补查及全池差额，见V197.md。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from check_shortlist195 import reconstruct
from main_data import ROOT
from omission_core import load
from priority_core import rankings

OUT = ROOT/"v197"


def independent(m,pool):
    weeks = pd.read_csv(ROOT/"v186/weekly.csv",keep_default_na=False)
    weeks = weeks[weeks.pool==pool].set_index("week_start")
    source = pd.read_csv(ROOT/"v168/checks"/pool/"orders.csv",index_col="day").order.str.split()
    table = pd.read_csv(OUT/"targets.csv",keep_default_na=False)
    records = {r.day:r for r in table[table.pool==pool].itertuples()}
    assert list(source.index)==list(records) and len(records)==60
    amount = m.amount.to_numpy()
    for day,event in records.items():
        start = pd.Timestamp(day).to_period("W").start_time.strftime("%Y-%m-%d")
        watch = set(weeks.at[start,"week"].split())
        cutoff = m.days.get_loc(weeks.at[start,"asof"])
        end = m.days.get_loc(day)
        assert end==m.days.get_loc(event.asof)+1 and 1<=end-cutoff<=5
        for i in range(cutoff+1,end+1):
            ranks = rankings(dict(codes=m.codes,turnover=amount[i-20:i],
                                  close=m.close[i-20:i],reference=m.reference[i-20:i]))
            for order in ranks.values():
                watch.update(order[:10])
        eligible = [c for c in source.at[day] if c in watch]
        assert len(eligible)==event.eligible and eligible[:5]==event.picks.split()
        assert event.lost.split()==[c for c in source.at[day][:5] if c not in watch]
        assert event.added.split()==[c for c in eligible[:5] if c not in source.at[day][:5]]
    return records


def run(pool):
    m = load(pool,OUT/"review").market
    events = independent(m,pool)
    totals = pd.read_csv(OUT/"summary.csv").set_index(["pool","rule"])
    baseline = pd.read_csv(ROOT/"v194/seats.csv",dtype={"code":str})
    results = []
    for rule in ("strict","sell"):
        current,buys,rights = reconstruct(m,events,OUT/pool/rule)
        ref = baseline[(baseline.pool==pool)&(baseline.rule==rule)].set_index(["day","code"]).pnl.to_dict()
        stats = totals.loc[(pool,rule)]
        assert rights==1 and abs(sum(current.values())-sum(ref.values())-stats.full_nav)<1e-5
        for k in sorted(set(current)|set(ref)):
            day,code = k
            change = current.get(k,0.)-ref.get(k,0.)
            kind = "common" if k in ref and k in current else "lost" if k in ref else "added"
            e = events[day]
            assert (kind=="lost")== (code in e.lost.split())
            assert (kind=="added")== (code in e.added.split())
            if day<stats["first"]:
                assert kind=="common"
            results.append(dict(pool=pool,rule=rule,day=day,mode=e.mode,code=code,kind=kind,
                                old=ref.get(k,0.),new=current.get(k,0.),change=change,buy=buys.get(k,0.)))
    return results


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        data = pd.DataFrame([r for part in workers.map(run,POOLS) for r in part])
    assert data.kind.value_counts().to_dict()==dict(common=2984,lost=16,added=16)
    table = data.groupby(["pool","rule","kind"]).change.sum().unstack()
    summary = pd.read_csv(OUT/"summary.csv").set_index(["pool","rule"])
    assert (table.sum(axis=1)-summary.full_nav).abs().max()<1e-5
    data.to_csv(OUT/"seats.csv",index=False)
    table.to_csv(OUT/"decomposition.csv")
    print(table.round(2))
