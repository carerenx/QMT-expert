# 离线分钟回放 python Stragety/Impulse/Impulse_v145_substitute.py。仅研究，见 V145.md。
# 2020年末指数内合成分前98，指数外前七逐一用成交额第八替换，另试第八到十四。
# 十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日，到期再评估。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿元，V137成交。
import pandas as pd
from main_data import ROOT
from selection_core import features_2020
from outside_turnover_core import candidates,substitutes
from fixed_pool_core import replay_lists
from validation_core import check_lock

OUT = ROOT/"v145"


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    universe = features_2020()
    base = candidates(universe)
    pools = substitutes(universe,base)
    pd.DataFrame(pools).to_csv(OUT/"members.csv",index=False)
    previous = pd.read_csv(ROOT/"v144/members.csv",dtype=str)
    assert all(pools[k]==previous[k].tolist() for k in ("combined","turn7"))
    replay_lists(pools,OUT)
