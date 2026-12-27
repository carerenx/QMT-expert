# 离线分钟复核 python Stragety/Impulse/Impulse_v171_matched.py。无实盘入口，见V171.md。
# 10点十日跌超4%优先取20日高波动五股持12日，三日涨超2.5%取滞后动量五股持3日，到期再评。
# 有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。相同股票缺席后重算前五、次五和随机。
# 急跌先半预算，第3日宽基收盘较首日10点转正则第4日按差额追加。普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from main_data import ROOT
from capital_core import POOLS,folder,compare
from matched_core import revised
from omission_core import CASH,REFERENCES,load,simulate

OUT = ROOT/"v171"
OMIT = ROOT/"v170"


def run(pool):
    inputs = load(pool,OUT)
    dest = OUT/"checks"/pool
    index = POOLS.index(pool)
    risk = pd.read_csv(OMIT/"results.csv",dtype={"excluded":str})
    results = []
    choices = []
    for rule,prior in REFERENCES.items():
        g = risk[(risk.pool==pool)&(risk.flat_rule==rule)]
        worst = g.sort_values(["final","excluded"]).iloc[0]
        assert worst.replayed
        code = worst.excluded
        table = pd.read_csv(prior/"checks"/pool/"picks.csv")
        source = {path:rows.set_index("day").picks.to_dict() for path,rows in table.groupby("path")}
        old = pd.read_csv(prior/"checks"/pool/"results.csv",index_col="start")
        for name in ["top","next"]+[f"r{i:03d}" for i in range(100)]:
            variant,edits = revised(inputs,source,index,code,name)
            row = simulate(inputs,variant,OUT,name,rule)
            path = folder(OUT/rule,name,CASH,pool,row["key"])
            original_name = "original" if name=="top" else name
            assert all(e["prior"]==source[original_name][e["day"]] for e in edits)
            diff = sum(e["changed"] for e in edits)
            if name=="top":
                compare(path,folder(OMIT/rule,code,CASH,pool,row["key"]))
                assert diff==worst.changed and abs(row["final"]-worst.final)<1e-6
            if not diff:
                compare(path,folder(prior,name,CASH,pool,row["key"]))
            for f in ("orders.csv","fills.csv"):
                assert not pd.read_csv(path/f,dtype={"code":str}).code.eq(code).any()
            row.update(excluded=code,changed=diff,previous=old.loc[original_name,"cagr"],
                       delta=row["cagr"]-old.loc[original_name,"cagr"])
            results.append(row)
            choices.extend(dict(pool=pool,flat_rule=rule,**e) for e in edits)
            if len(results)%20==0:
                print("verified",pool,rule,len(results),flush=True)
        pd.DataFrame(results).to_csv(dest/"results.csv",index=False)
        pd.DataFrame(choices).to_csv(dest/"choices.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for name in ("results","choices"):
        filename = name+".csv"
        tables = [pd.read_csv(OUT/"checks"/k/filename,dtype=str) for k in POOLS]
        df = pd.concat(tables,ignore_index=True)
        assert len(df)==(1020 if name=="results" else 61200)
        df.to_csv(OUT/filename,index=False)
