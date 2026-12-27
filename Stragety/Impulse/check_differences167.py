# 离线归因 python Stragety/Impulse/check_differences167.py。无实盘入口，见V167.md。
# 对各池各档全年收益差和分钟回撤差最大的启动案例，核对首笔申报变化与各股票每日贡献。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS,BASE,folder
from contribution_core import contributions,contrast,first_order,risk
from main_data import ROOT,times
from selection_core import calendar,market_cache

OUT = ROOT/"v167"
REF = ROOT/"v166"


def inspect(pool):
    dest = OUT/"audit"/pool
    dest.mkdir(exist_ok=True,parents=True)
    members = pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna().tolist()
    marks = {}
    cache,days = market_cache(set(members),dest,marks)
    assert len(days)==1437 and set(cache)==set(members)|{"510300"}==set(marks)
    clock = times(calendar())[-len(days)*241:].to_numpy().reshape(-1,241)
    df = pd.read_csv(OUT/"pairs.csv",dtype={"start":str})
    q = df[(df.label=="quarter")&(df.pool==pool)]
    cases = []
    for cash,g in q.groupby("center"):
        assert len(g)==38
        for metric in ("magnitude","change_dd"):
            x = g.loc[g[metric].idxmax()]
            label = metric+"_"+str(cash)
            base = folder(REF,x.start,cash,pool,x.key)
            side = folder(OUT,x.start,x.capital,pool,x.key)
            targets = pd.read_csv(ROOT/"v161"/pool/(x.start+"_targets.csv"),index_col=0,dtype=str)
            indices = days.get_indexer(pd.to_datetime(targets.index))
            assert min(indices)>=0
            section = clock[indices]
            metrics = {}
            for key,path,amount,depth in [("center",base,cash,x.ref_minute_dd),("side",side,x.capital,x.minute_dd)]:
                r = risk(pool,path,amount,targets,cache,marks,days,section,depth)
                metrics.update({key+"_"+k:v for k,v in r.items()})
            pair = contrast(contributions(base,cash,cache,days),contributions(side,x.capital,cache,days))
            assert abs(pair.delta.sum()-x.delta_gain)<1e-8
            pair.to_csv(dest/(label+".csv"),index=False)
            stocks = pair.groupby("code").delta.sum()
            effects = pair.groupby("day").delta.sum()
            stock = stocks.abs().idxmax()
            date = effects.abs().idxmax()
            different = pair[pair.different]
            missing = pair[pair.absent]
            order = first_order(base,side)
            row = dict(pool=pool,metric=metric,center=cash,capital=x.capital,start=x.start,
                       base_gain=x.ref_gain,near_gain=x.gain,delta=x.delta_gain,dd_change=x.delta_minute_dd,
                       first_holding=different.day.min() if len(different) else "",
                       first_missing=missing.day.min() if len(missing) else "",different=len(different),
                       missing=len(missing),stock=stock,stock_delta=stocks[stock],
                       day_effect=date,day_delta=effects[date],**metrics)
            row.update({"order_"+k:v for k,v in order.items()})
            cases.append(row)
    assert len(cases)==6
    return cases


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        rows = [x for part in workers.map(inspect,POOLS) for x in part]
    assert len(rows)==30
    pd.DataFrame(rows).to_csv(OUT/"audit/cases.csv",index=False)
    print("verified",len(rows))
