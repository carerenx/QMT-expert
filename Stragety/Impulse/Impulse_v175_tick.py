# 离线敏感性核验 python Stragety/Impulse/Impulse_v175_tick.py。无实盘入口，见V175.md。
# 10点510300十日跌超4%优先取20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。只扰动ETF起点价，价格差0.001元。
# 急跌先半预算，第3日收盘相对起点转正则第4日差额追加。普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import pandas as pd
from capital_core import POOLS,folder,compare
from etf_tick_core import quotes,schedule,guardrails
from main_data import ROOT
from omission_core import CASH,REFERENCES,load,simulate,prefix

OUT = ROOT/"v175"


def run(pool):
    inputs = load(pool,OUT)
    dest = OUT/"checks"/pool
    table = quotes(inputs.market)
    base,adds,decisions,dates = schedule(inputs,table,0)
    guard = guardrails(inputs,table,dates)
    guard.to_csv(dest/"distances.csv",index=False)
    alternatives = [("original",0,None),("minus",-1,None),("plus",1,None)]
    for item in guard[guard.change|guard.flip].itertuples():
        alternatives.append((item.day+"_"+str(item.delta),item.delta,item.day))
    events = []
    results = []
    for name,sign,day in alternatives:
        plan,refill,checks,choices = schedule(inputs,table,sign,day)
        targets = plan[0]
        different = targets.ne(base[0]).any(axis=1)
        duration = different.groupby((~different).cumsum()).sum().max()
        changes = set(targets.index[different])|adds.symmetric_difference(refill)
        mode = {r[0]:r[1] for r in plan[2]}
        normal = {r[0]:r[1] for r in base[2]}
        changed_signals = [d for d in sorted(set(mode)|set(normal)) if mode.get(d)!=normal.get(d)]
        for d in changed_signals:
            events.append(dict(pool=pool,scenario=name,day=d,original=normal.get(d,"-"),other=mode.get(d,"-")))
        for rule in REFERENCES:
            row = simulate(replace(inputs,adds=refill),plan,OUT,name,rule)
            source = folder(REFERENCES[rule],"original",CASH,pool,row["key"])
            path = folder(OUT/rule,name,CASH,pool,row["key"])
            if not changes:
                assert plan[1]==base[1]
                compare(path,source)
            else:
                baseline = {f:pd.read_csv(source/f,dtype={"code":str}) for f in ("daily.csv","orders.csv","fills.csv")}
                prefix(path,baseline,str(min(changes).date()),set())
            row.update(delta=sign,only=day,changed=int(different.sum()),longest=int(duration),
                       decisions=len(choices),different_events=len(changed_signals),adds=len(refill),
                       different_adds=len(refill.symmetric_difference(adds)),dip=len(checks),
                       direct=int(guard[guard.delta==sign].change.sum()) if day is None else int(day in changed_signals))
            results.append(row)
    pd.DataFrame(results).to_csv(dest/"results.csv",index=False)
    pd.DataFrame(events,columns=["pool","scenario","day","original","other"]).to_csv(dest/"events.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","events","distances"):
        filename = name+".csv"
        tables = [pd.read_csv(OUT/"checks"/k/filename,dtype=str) for k in POOLS]
        if name=="distances":
            for table in tables:
                pd.testing.assert_frame_equal(table,tables[0])
            tables = tables[:1]
        pd.concat(tables,ignore_index=True).to_csv(OUT/filename,index=False)
