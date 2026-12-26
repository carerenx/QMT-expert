# 离线复核 python Stragety/Impulse/Impulse_v152_restart.py。只写模拟账本，无实盘入口，见 V152.md。
# V81十日跌超4%优先取20日高波动五股持12日，三日涨超2.5%则取滞后动量五股持3日。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。到期再评估。
# V147三种预算，压力下先卖后买，纯退出最长60分钟，逐分钟恢复，余量再撮合10分钟。
from pathlib import Path
from tempfile import TemporaryDirectory
import pandas as pd
from main_data import ROOT
from selection_core import market_cache,assemble_pool
from fixed_pool_core import decisions
from check_pool142 import labels
from paper_session_core import generate
from validation_core import check_lock

OUT = ROOT/"v152"


def compare(tables,pool,policy):
    name = pool if policy=="full" else pool+"_"+policy
    dest = OUT/name
    dest.mkdir(exist_ok=True)
    for key,df in tables.items():
        if "date" in df:
            df["date"] = df.date.dt.strftime("%Y-%m-%d")
        df.to_csv(dest/(key+".csv"),index=False)
    source = ROOT/"v147/strict/10"/name/"1_long"
    for key,df in tables.items():
        old = pd.read_csv(source/(key+".csv"),dtype={"code":str})
        pd.testing.assert_frame_equal(df,old,check_dtype=False,rtol=0,atol=1e-7,obj=name+"/"+key)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = pd.read_csv(ROOT/"v147/members.csv",dtype=str)
    cache,days = market_cache(set(pools.original)|set(pools.turn7),OUT)
    print("coverage",len(cache),days[0],days[-1],flush=True)
    output = []
    for k in ("turn7","original"):
        m = assemble_pool(k,pools[k].tolist(),cache,days)
        targets,signals = decisions(m)
        targets.index = targets.index.strftime("%Y-%m-%d")
        schedule = labels(targets,signals)
        for policy in ("full","half","lots"):
            with TemporaryDirectory(dir=OUT) as temp:
                tables,result = generate(Path(temp)/"paper.db",m,schedule,policy)
                compare(tables,k,policy)
                output.append(result)
                print(k,policy,result.orders.sum(),result.fills.sum(),result.minutes.sum(),flush=True)
            pd.concat(output,ignore_index=True).to_csv(OUT/"days.csv",index=False)
        del m
