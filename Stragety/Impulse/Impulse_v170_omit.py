# 离线分钟核验 python Stragety/Impulse/Impulse_v170_omit.py。无实盘入口，见V170.md。
# 宽基10点十日跌超4%优先选20日高波动五股持12日，三日涨超2.5%选滞后动量五股持3日。到期再评。
# 有量、3至90元、涨跌绝对值低于9.3%、20日成交额中位至少1亿。逐只排除，按同一时刻合格顺序递补。
# 急跌先半预算，第3日宽基收盘相对第1日10点转正则第4日按差额追加。普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS,folder
from main_data import ROOT
from omission_core import CASH,REFERENCES,load,exclude,simulate,prefix

OUT = ROOT/"v170"


def run(pool):
    inputs = load(pool,OUT)
    dest = OUT/"checks"/pool
    originals = {}
    frames = {}
    for rule in REFERENCES:
        originals[rule] = simulate(inputs,inputs.experiment,OUT,"original",rule)
        path = folder(OUT/rule,"original",CASH,pool,"1_long")
        frames[rule] = {f:pd.read_csv(path/f,dtype={"code":str}) for f in ("orders.csv","daily.csv","fills.csv")}
    results = []
    edits = []
    for code in inputs.market.codes[1:]:
        variant,changes = exclude(inputs.experiment,inputs.ranking,{code})
        for item in changes:
            assert item["removed"]==code and item["replacement"]==inputs.ranking[item["day"]][5]
            edits.append(dict(pool=pool,**item))
        for rule,base in originals.items():
            if changes:
                row = simulate(inputs,variant,OUT,code,rule)
                path = folder(OUT/rule,code,CASH,pool,row["key"])
                prefix(path,frames[rule],changes[0]["day"],{code})
            else:
                assert variant[0].equals(inputs.experiment[0])
                row = base.copy()
            row.update(excluded=code,changed=len(changes),dip=sum(x["mode"]=="dip" for x in changes),
                       jump=sum(x["mode"]=="jump" for x in changes),replayed=bool(changes),
                       relative=row["final"]/base["final"]-1,delta_cagr=row["cagr"]-base["cagr"],
                       delta_dd=row["minute_dd"]-base["minute_dd"])
            results.append(row)
        if len(results)%40==0:
            print("verified",pool,len(results),flush=True)
    assert len(edits)==300 and len(results)==2*(len(inputs.market.codes)-1)
    pd.DataFrame(edits).to_csv(dest/"changes.csv",index=False)
    pd.DataFrame(results).to_csv(dest/"results.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","changes"):
        filename = name+".csv"
        tables = [pd.read_csv(OUT/"checks"/k/filename,dtype=str) for k in POOLS]
        table = pd.concat(tables,ignore_index=True)
        assert len(table)==(1144 if name=="results" else 1500)
        table.to_csv(OUT/filename,index=False)
