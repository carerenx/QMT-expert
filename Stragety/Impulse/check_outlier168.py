# 离线复核 python Stragety/Impulse/check_outlier168.py。无实盘入口，见V168.md。
# 对排名对照中所有单股超30%的路径追溯首次超线与持有期价格，不剔除股票。
import pandas as pd
from capital_core import BASE,folder,sample
from contribution_core import contributions
from fixed_pool_core import decisions
from main_data import ROOT,times
from selection_core import calendar,market_cache,assemble_pool
from weight_core import trace

OUT = ROOT/"v168"


def inspect(pool,table,chosen):
    directory = OUT/"audit"/pool
    directory.mkdir(exist_ok=True,parents=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(members),directory,marks)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}==set(marks)
    m = assemble_pool(pool,members,cache,days)
    plans,signals = decisions(m)
    experiment,targets,adds = sample(m,plans,signals,"20210104","continuous")
    grid = times(calendar())[-len(plans)*241:].to_numpy().reshape(-1,241)
    limits = {str(d.date()):v for d,v in experiment[1].items()}
    refill = {str(d.date()) for d in adds}
    rows = []
    for x in table.itertuples():
        path = folder(OUT,x.start,50000,pool,x.key)
        stocks = chosen[chosen.path==x.start].set_index("day").picks
        goals = targets.copy()
        for day,mode,i,n,hold in experiment[2]:
            goals.iloc[i:i+n] = [stocks[day].split()]*n
        stats,spans,buys = trace(path,goals,50000,True,cache,marks,days,grid,limits,refill,cap=("all",.25))
        assert abs(stats["peak"]-x.peak)<1e-8 and abs(stats["minute_dd"]-x.minute_dd)<1e-8
        gains = contributions(path,50000,cache,days)
        for span in spans:
            if span["peak"]<=.3:
                continue
            c = span["code"]
            part = gains[gains.code==c]
            interval = part[part.day.between(span["entry"],span["end"])]
            recent = [b for b in buys if b["code"]==c and b["buy_date"]==span["buy_date"]]
            assert len(recent)==1
            row = dict(pool=pool,account=x.start,**span)
            row.update(stock_return=part.contribution.sum(),interval_profit=interval.profit.sum(),
                       interval_return=interval.contribution.sum(),gain=x.gain,at_buy=recent[0]["at_buy"],
                       last_price=recent[0]["price"])
            rows.append(row)
    return rows


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    data = pd.read_csv(OUT/"results.csv")
    choices = pd.read_csv(OUT/"picks.csv")
    selected = data[data.peak>.3]
    rows = []
    for pool,g in selected.groupby("pool"):
        rows.extend(inspect(pool,g,choices[choices.pool==pool]))
    result = pd.DataFrame(rows)
    assert result.groupby(["pool","account"]).ngroups==len(selected)
    result.to_csv(OUT/"audit/spans.csv",index=False)
    print(result.groupby(["pool","direct","code"]).peak.agg(["size","max"]))
