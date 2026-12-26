# 离线分钟回放 python Stragety/Impulse/Impulse_v146_pairs.py。无实盘入口，见 V146.md。
# 追加 --donors 仅对两组缺席股票轮换第八至十四名递补，压力strict余单10分钟。
# 2020年末指数内合成分前98，指数外成交额前七任意两只用第八、第九递补。
# 十日跌超4%高波动五股持12日优先，三日涨超2.5%滞后动量五股持3日。到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿元，V137成交。
import argparse
from itertools import combinations
import pandas as pd
from main_data import ROOT
from selection_core import features_2020,market_cache,assemble_pool
from outside_turnover_core import candidates
from fixed_pool_core import replay_lists,decisions,simulate
from validation_core import check_lock

OUT = ROOT/"v146"


def alternate(base,ranked):
    out = OUT/"donors"
    out.mkdir(parents=True,exist_ok=True)
    pools = dict(combined=base["combined"],turn7=base["turn7"])
    for code in ("002466","600536"):
        left = set(pools["turn7"])-{"002400",code}
        assert len(left)==103
        token = "out_"+code+"_"
        pools[token+"none"] = sorted(left)
        for a,b in combinations(ranked[7:14],2):
            pools[token+a+"_"+b] = sorted(left|{a,b})
    assert len(pools)==46
    pd.DataFrame({k:pd.Series(v) for k,v in pools.items()}).to_csv(out/"members.csv",index=False)
    cache,days = market_cache(set().union(*pools.values()),out)
    print("coverage",len(cache),days[0],days[-1],flush=True)
    rows = []
    for k,codes in pools.items():
        m = assemble_pool(k,codes,cache,days)
        plans,signals = decisions(m)
        plans.to_csv(out/(k+"_targets.csv"))
        signals.to_csv(out/(k+"_signals.csv"),index=False)
        rows.append(simulate(m,plans,out,True,"strict",10,baseline="combined"))
        pd.DataFrame(rows).to_csv(out/"results.csv",index=False)
        del m


def experiment(donors):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    features = features_2020()
    base = candidates(features)
    outside = features.loc[~features.index300].sort_index()
    ranked = outside.sort_values("turnover",ascending=False,kind="stable").index[:14].tolist()
    if donors:
        alternate(base,ranked)
        return
    pools = dict(combined=base["combined"],turn7=base["turn7"])
    assert set(ranked[:7])==set(pools["turn7"])-set(base["top98"])
    for a,b in combinations(ranked[:7],2):
        pools["remove_"+a+"_"+b] = sorted((set(pools["turn7"])-{a,b})|set(ranked[7:9]))
    assert len(pools)==23 and all(len(set(v))==105 for v in pools.values())
    pd.DataFrame(pools).to_csv(OUT/"members.csv",index=False)
    replay_lists(pools,OUT)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--donors",action="store_true")
    experiment(parser.parse_args().donors)
