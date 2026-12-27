# 离线检查 python Stragety/Impulse/Impulse_v179_reset.py。无实盘入口，见V179.md。
# 19个季度起点及近期一年，等待原日历或空仓首日重置。10点宽基十日跌超4%优先选20日高波动五股持12日，
# 三日涨超2.5%取滞后动量五股持3日，到期重评。有量、3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。
# 急跌先半预算，第三日调整收盘较首日10点转正才在第四日差额追加。普通新买限25%，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS,sample,windows,folder,compare
from fixed_pool_core import decisions
from main_data import ROOT
from omission_core import CASH,REFERENCES,load,prefix
from restart_signal_core import opportunities,launch,confirmed,changes,exercise

OUT = ROOT/"v179"


def run(pool):
    inputs = load(pool,OUT)
    dest = OUT/"checks"/pool
    m = inputs.market
    plans,signals = decisions(m)
    available = opportunities(m)
    results = []
    choices = []
    for start,label in windows():
        if label=="continuous":
            continue
        wait,_,old = sample(m,plans,signals,start,label)
        dates = wait[0].index
        active,events = launch(dates,available,dates[0])
        reset,new = confirmed(m,active,events)
        diff = changes(wait,reset)
        apart = wait[2]!=reset[2] or diff["days"]>0 or old!=new
        for action,variant in (("wait",wait),("reset",reset)):
            for day,mode,i,n,hold in variant[2]:
                names = " ".join(variant[0].iloc[i])
                assert available[day]["mode"]==mode and available[day]["picks"]==names
                choices.append(dict(pool=pool,start=start,policy=action,day=day,mode=mode,
                                    index=i,days=n,hold=hold,picks=names))
        for rule in REFERENCES:
            baseline = {}
            for action,variant,adds in (("wait",wait,old),("reset",reset,new)):
                row,path,nav = exercise(inputs,variant,adds,OUT/action,start,rule)
                if action=="wait":
                    original = path
                    if rule=="strict":
                        compare(path,folder(ROOT/"v166",start,CASH,pool,row["key"]))
                    if apart:
                        baseline = {f:pd.read_csv(path/f,dtype={"code":str})
                                    for f in ("daily.csv","orders.csv","fills.csv")}
                elif not apart:
                    compare(path,original)
                else:
                    assert diff["first_difference"]
                    prefix(path,baseline,diff["first_difference"],set())
                row.pop("cagr")
                row.update(**diff,action=action,label=label,apart=apart,
                           extra_adds=len(new^old),first_index=variant[2][0][2])
                results.append(row)
    pd.DataFrame(results).to_csv(dest/"results.csv",index=False)
    pd.DataFrame(choices).to_csv(dest/"choices.csv",index=False)
    print("verified",pool,len(results),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    for file in ("results.csv","choices.csv"):
        tables = [pd.read_csv(OUT/"checks"/pool/file,dtype=str) for pool in POOLS]
        df = pd.concat(tables,ignore_index=True)
        if file=="results.csv":
            assert len(df)==400
        df.to_csv(OUT/file,index=False)
