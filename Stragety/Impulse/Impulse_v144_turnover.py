# 离线分钟回放 python Stragety/Impulse/Impulse_v144_turnover.py。无实盘入口，详见 V144.md。
# 2020年末指数内合成分前98加指数外成交额前7。十日跌超4%高波动五股持12日优先，三日涨超2.5%滞后动量五股持3日。
# 10点有量、3至90元、绝对涨跌低于9.3%、前20日成交额中位至少1亿元，V137成交，到期再评估。
import pandas as pd
from main_data import ROOT
from selection_core import features_2020
from outside_turnover_core import candidates
from fixed_pool_core import replay_lists
from validation_core import check_lock

OUT = ROOT/"v144"


def replay():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(parents=True,exist_ok=True)
    pools = candidates(features_2020())
    pd.DataFrame({k:pd.Series(v) for k,v in pools.items()}).to_csv(OUT/"members.csv",index=False)
    old = pd.read_csv(ROOT/"v142/members.csv",dtype=str)
    assert pools["combined"]==old.combined.tolist()
    pools["original"] = old.original.tolist()
    replay_lists(pools,OUT)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    replay()
