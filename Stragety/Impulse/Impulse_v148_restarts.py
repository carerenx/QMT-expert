# 离线分钟回放 python Stragety/Impulse/Impulse_v148_restarts.py。无实盘入口，见 V148.md。
# 2021年初起每季空仓启动，等下一次新触发，独立12个月。1、3、5、10万元。比较V147三种预算。
# 十日跌超4%高波动五股持12日优先，三日涨超2.5%滞后动量五股持3日。到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿。V137压力strict余单10分钟。
# 追加 --latest 单独核验截至2026-08-06的最近12个月。
# V149 追加 --near 运行上下1%资金敏感性，--near --latest 另跑末年。见 V149.md。
import argparse
import pandas as pd
from main_data import ROOT
from selection_core import market_cache,assemble_pool,features_2020
from outside_turnover_core import candidates
from fixed_pool_core import decisions
from validation_core import check_lock
from restart_core import window,case

OUT = ROOT/"v148"


def replay(latest,near=False):
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    root = ROOT/"v149" if near else OUT
    capitals = (29700,30300,99000,101000) if near else (30000,10000,50000,100000)
    out = root/"latest" if latest else root
    out.mkdir(parents=True,exist_ok=True)
    lists = pd.read_csv(ROOT/"v147/members.csv",dtype=str)
    formation = candidates(features_2020())
    pools = {k:lists[k].tolist() for k in ("turn7","original","combined")}
    assert all(formation[k]==pools[k] for k in ("turn7","combined"))
    pd.DataFrame(pools).to_csv(out/"members.csv",index=False)
    cache,days = market_cache(set().union(*pools.values()),out)
    assert len(cache)==148
    print("coverage",len(cache),days[0],days[-1],flush=True)
    rows = []
    starts = pd.date_range("2021-01-01","2025-07-01",freq="QS")
    assert len(starts)==19
    if latest:
        starts = [pd.Timestamp("2025-08-07")]
    for label,codes in pools.items():
        m = assemble_pool(label,codes,cache,days)
        plans,signals = decisions(m)
        original = pd.read_csv(ROOT/"v147"/(label+"_signals.csv"))
        assert signals.equals(original)
        for begin in starts:
            end = begin+pd.DateOffset(years=1)
            experiment = window(plans,signals,begin,end)
            for capital in capitals:
                for arm in ("full","half","lots"):
                    rows.append(case(m,experiment,out,begin.strftime("%Y%m%d" if latest else "%Y%m"),capital,arm))
            pd.DataFrame(rows).to_csv(out/"results.csv",index=False)
            print(label,begin,len(rows),flush=True)
        del m


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("--latest",action="store_true")
    parser.add_argument("--near",action="store_true")
    args = parser.parse_args()
    replay(args.latest,args.near)
