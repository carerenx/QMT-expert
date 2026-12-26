# 离线分钟回放 python Stragety/Impulse/Impulse_v147_budget.py。无实盘入口，见 V147.md。
# 十日跌超4%高波动五股持12日优先，三日涨超2.5%滞后动量五股持3日。到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。V137成交。
# 仅急跌新买预算减半，另测预算不足一手时优先覆盖最多股票、同数按原排名。六池分开验证。
import pandas as pd
from main_data import ROOT
from selection_core import market_cache,assemble_pool
from fixed_pool_core import decisions,simulate
from shortage_core import Shortage
from validation_core import check_lock

OUT = ROOT/"v147"


def replay():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    versions = dict(turn7="v144",original="v142",combined="v144",next7="v145",
                    remove_002466_002400="v146",remove_600536_002400="v146")
    pools = {k:pd.read_csv(ROOT/v/"members.csv",dtype=str)[k].tolist() for k,v in versions.items()}
    assert all(len(set(codes))==105 for codes in pools.values())
    pd.DataFrame(pools).to_csv(OUT/"members.csv",index=False)
    cache,days = market_cache(set().union(*pools.values()),OUT)
    print("coverage",len(cache),days[0],days[-1],flush=True)
    rows = []
    for k,codes in pools.items():
        m = assemble_pool(k,codes,cache,days)
        plans,signals = decisions(m)
        prior = pd.read_csv(ROOT/versions[k]/(k+"_targets.csv"),index_col=0,dtype=str)
        assert plans.index.strftime("%Y-%m-%d").tolist()==prior.index.tolist()
        assert [str(c) for c in plans.columns]==list(prior.columns)
        assert plans.values.tolist()==prior.values.tolist()
        limits = dict.fromkeys(plans.index,1.)
        for event in signals.itertuples():
            if event.mode=="dip":
                i = plans.index.get_loc(event.day)
                for d in plans.index[i:i+12]:
                    limits[d] = .5
        for arm in ("full","half","lots"):
            m.pool = k if arm=="full" else k+"_"+arm
            plans.to_csv(OUT/(m.pool+"_targets.csv"))
            signals.to_csv(OUT/(m.pool+"_signals.csv"),index=False)
            for stress in (True,False):
                for rule in ("strict","sell"):
                    for window in (1,10):
                        cap = None if arm=="full" else limits
                        allocator = Shortage(m.codes,plans) if arm=="lots" else None
                        row = simulate(m,plans,OUT,stress,rule,window,baseline=k,limits=cap,shortage=allocator)
                        path = OUT/rule/str(window)/m.pool/row["key"]
                        daily = pd.read_csv(path/"daily.csv",index_col="day")
                        row.update(base=k,arm=arm,lost=daily.missing.sum(),shortages=0)
                        if allocator:
                            columns = "day code held slot required original assigned".split()
                            pd.DataFrame(allocator.log,columns=columns).to_csv(path/"budget.csv",index=False)
                            row["shortages"] = len(allocator.budgets)
                        rows.append(row)
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        del m


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    replay()
