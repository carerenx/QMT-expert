# 离线分钟回放 python Stragety/Impulse/Impulse_v143_boundary.py。见 V143.md，无实盘入口。
# 交换原池七只指数外股，检验V142差异。十日跌超4%高波动五股持12日优先，三日涨超2.5%滞后动量五股持3日。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿元，V137成交，到期再评估。
import pandas as pd
from main_data import ROOT
from selection_core import score_2020,groups,market_cache,assemble_pool
from fixed_pool_core import decisions,simulate
from index_core import exchange,restore_one
from validation_core import check_lock

OUT = ROOT/"v143"


def replay():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    scores = score_2020()
    pools = exchange(groups(scores),scores.index)
    pd.DataFrame({k:pd.Series(v) for k,v in pools.items()}).to_csv(OUT/"members.csv",index=False)
    cache,days = market_cache(pools["original"]+pools["combined"],OUT)
    assert len(cache)==143
    print("coverage",len(cache),days[0],days[-1],flush=True)
    books = {}
    rows = []
    for k in [*pools,"old_restore","new_restore"]:
        base = "original" if k in ("original","minus","old_swap","old_restore") else "combined"
        if k.endswith("_restore"):
            swap = k.replace("_restore","_swap")
            plans,signals = restore_one(*books[swap],*books[base])
            codes = sorted(set(pools[base])|set(pools[swap]))
            m = assemble_pool(k,codes,cache,days)
        else:
            m = assemble_pool(k,pools[k],cache,days)
            plans,signals = decisions(m)
        books[k] = (plans,signals)
        baseline = books[base][1]
        assert signals[["day","mode"]].equals(baseline[["day","mode"]])
        overlap = [len(set(x.split()) & set(y.split())) for x,y in zip(signals.picks,baseline.picks,strict=True)]
        plans.to_csv(OUT/(k+"_targets.csv"))
        signals.to_csv(OUT/(k+"_signals.csv"),index=False)
        for stress in (True,False):
            for rule in ("strict","sell"):
                for window in (1,10):
                    row = simulate(m,plans,OUT,stress,rule,window,baseline=base)
                    row.update(base=base,changes=sum(n<5 for n in overlap),same=sum(overlap))
                    rows.append(row)
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        del m


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    replay()
