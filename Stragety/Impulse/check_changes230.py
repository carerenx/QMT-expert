# 只读输入复核 python Stragety/Impulse/check_changes230.py。离线无实盘，须已完成V230，见V230.md。
# 按各轮每个目标重建持仓、可卖、分红及费后净贡献，将现金差拆为移除、替补和同席位三项。
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace
import pandas as pd
from change_limit_core import PAIRS,names,reference
from formation_window_core import checked_market
from main_data import ROOT
from seat_ledger_core import reconstruct

OUT = ROOT/"v230"


def seats(m,pair,rule):
    log = pd.read_csv(reference(m.pool,rule)/"minutes.csv",keep_default_na=False,index_col="day")
    path = OUT/m.pool/pair/rule
    now = pd.read_csv(path/"minutes.csv",keep_default_na=False,index_col="day")
    assert log.index.equals(now.index)
    events = {}
    for i,day in enumerate(log.index):
        mode = log.at[day,"mode"]
        left = log.at[day,"left"]
        if (mode,left) in (("dip",11),("jump",2)):
            picks = now.at[day,"picks"]
            assert len(set(picks.split()))==5
            assert now.picks.iloc[i:i+left+1].eq(picks).all()
            events[day] = SimpleNamespace(mode=mode,end=log.index[i+left],picks=picks)
        elif mode=="cash":
            assert now.at[day,"picks"]==""
    pnl,_,rights = reconstruct(m,events,path,formation_window=True)
    assert len(pnl)==220
    return pnl,rights


def run(pool):
    dest = OUT/"review"
    (dest/pool).mkdir(exist_ok=True,parents=True)
    m = checked_market(pool,dest,sorted(names()[pool]))[0]
    audit = pd.read_csv(OUT/"changes.csv",keep_default_na=False,dtype=str)
    delta = pd.read_csv(OUT/"diff.csv").set_index(["pair","pool","rule"])
    results = []
    for rule in ("strict","sell"):
        baseline,_ = seats(m,"full",rule)
        for pair in PAIRS:
            if pool not in pair.split("_"):
                continue
            current,rights = seats(m,pair,rule)
            ref = audit[(audit.pool==pool)&(audit.pair==pair)].set_index("day")
            for which,keys in (("lost",baseline.keys()-current.keys()),("added",current.keys()-baseline.keys())):
                assert keys=={(day,c) for day,row in ref.iterrows() for c in row[which].split()}
            assert abs(sum(current.values())-sum(baseline.values())-delta.at[(pair,pool,rule),"cash"])<1e-5
            for k in sorted(current.keys()|baseline.keys()):
                kind = "common" if k in baseline and k in current else "lost" if k in baseline else "added"
                results.append(dict(pair=pair,pool=pool,rule=rule,day=k[0],code=k[1],kind=kind,rights=rights,
                                    base=baseline.get(k,0.),new=current.get(k,0.),
                                    difference=current.get(k,0.)-baseline.get(k,0.)))
    return results


def report(table):
    by = ["pair","pool","rule"]
    assert table.kind.value_counts().to_dict()==dict(lost=54,added=54,common=3466)
    assert not table.duplicated(by+["day","code"]).any()
    grouped = table.groupby(by+["kind"]).difference.sum().unstack()
    grouped["direct"] = grouped.lost+grouped.added
    grouped["total"] = grouped.direct+grouped.common
    stats = pd.read_csv(OUT/"diff.csv").set_index(by)
    assert (grouped.total-stats.cash).abs().max()<1e-5
    sept = table[table.day=="2024-09-13"]
    grouped["sept_direct"] = sept[sept.kind!="common"].groupby(by).difference.sum().reindex(grouped.index,fill_value=0.)
    grouped["sept_all"] = sept.groupby(by).difference.sum()
    assert (grouped.sept_all-stats.sept_net).abs().max()<1e-5
    table.to_csv(OUT/"seats.csv",index=False)
    grouped.to_csv(OUT/"contributions.csv")
    print(grouped[["direct","common","total","sept_direct","sept_all"]].round(2).to_string())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        report(pd.DataFrame([row for group in workers.map(run,names()) for row in group]))
