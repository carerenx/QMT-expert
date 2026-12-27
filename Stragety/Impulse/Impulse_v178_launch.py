# 离线核验 python Stragety/Impulse/Impulse_v178_launch.py。无实盘入口，见V178.md。
# 2021年1月4、5或6日空仓重置。10点510300十日跌超4%优先选20日高波动五股持12日，
# 三日涨超2.5%取滞后动量五股持3日，到期重评。有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。
# 急跌先半预算，第三日调整收盘较首日10点转正才在第四日差额追加。普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS,folder,compare
from main_data import ROOT
from omission_core import CASH,REFERENCES,load
from restart_signal_core import opportunities,launch,confirmed,changes,exercise

OUT = ROOT/"v178"


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    base = inputs.experiment
    dates = base[0].index
    dest = OUT/"checks"/pool
    available = opportunities(m)
    pd.DataFrame(available.values()).to_csv(dest/"eligible.csv",index=False)
    rows = []
    triggers = []
    for first in dates[:3]:
        tag = first.strftime("%Y%m%d")
        plans,signals = launch(dates,available,first)
        variant,adds = confirmed(m,plans,signals)
        assert signals.iloc[0].day==str(first.date()) and signals.iloc[0]["mode"]=="jump"
        if tag=="20210106":
            assert plans.values.tolist()==base[0].values.tolist() and variant[1:]==base[1:] and adds==inputs.adds
        plans.to_csv(dest/(tag+"_targets.csv"))
        triggers.extend(dict(pool=pool,start=tag,**item) for item in signals.to_dict("records"))
        diff = changes(base,variant)
        for rule,source in REFERENCES.items():
            row,path,nav = exercise(inputs,variant,adds,OUT,tag,rule)
            if tag=="20210106":
                compare(path,folder(source,"original",CASH,pool,row["key"]))
            cut = nav.loc[:"2023-12-31"].iloc[-1]
            older = nav.loc[:"2021-01-31"].iloc[-1]
            row.update(**diff,before=cut/CASH-1,after=row["final"]/cut-1,
                       january=older/CASH-1,subsequent=row["final"]/older-1,extra_adds=len(inputs.adds^adds))
            rows.append(row)
    pd.DataFrame(triggers).to_csv(dest/"signals.csv",index=False)
    pd.DataFrame(rows).to_csv(dest/"results.csv",index=False)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for f in ("results.csv","signals.csv"):
        frames = [pd.read_csv(OUT/"checks"/p/f,dtype=str) for p in POOLS]
        pd.concat(frames,ignore_index=True).to_csv(OUT/f,index=False)
