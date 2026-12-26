# 离线分钟回放 python Stragety/Impulse/Impulse_v142_preselect.py。无实盘入口，见 V142.md。
# 2020年末在指数内按结构与走势等权取105只，2021年首个新触发起交易。V137执行。
# 十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 10点3至90元、涨跌绝对值低于9.3%、有量、20日成交额中位至少1亿。到期再评估。
import pandas as pd
from main_data import ROOT
from selection_core import score_2020,groups,market_cache,assemble_pool
from fixed_pool_core import decisions,simulate
from validation_core import check_lock

OUT = ROOT/"v142"


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    scores = score_2020()
    pools = groups(scores)
    scores.to_csv(OUT/"scores.csv")
    pd.DataFrame({k:pd.Series(v) for k,v in pools.items()}).to_csv(OUT/"members.csv",index=False)
    cache,days = market_cache(pools["original"]+pools["combined"],OUT)
    assert len(cache)==143
    print("coverage",len(cache),days[0],days[-1],flush=True)
    results = []
    for label,codes in pools.items():
        m = assemble_pool(label,codes,cache,days)
        plans,signals = decisions(m)
        plans.to_csv(OUT/(label+"_targets.csv"))
        signals.to_csv(OUT/(label+"_signals.csv"),index=False)
        for stress in (True,False):
            for rule in ("strict","sell"):
                for window in (1,10):
                    results.append(simulate(m,plans,OUT,stress,rule,window))
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
        del m
