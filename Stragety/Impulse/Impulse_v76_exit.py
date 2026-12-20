# 离线回测：python Stragety/Impulse/Impulse_v76_exit.py。无实盘。详见 V73.md。
# 沪深主板10日动量前三，510300前5日至10点涨2%或2/10日跌2/4%后开盘回升。
# 各持5/8/12日，比较无止损、固定或跟踪跌3/5%、涨6%离场。
from itertools import product
from portfolio_core import STUDY, leaders, timing, manage, exit_inputs


def variants(f,minute):
    ids = leaders(f.mask,f.ret[10])
    inputs = exit_inputs(f)
    for params in product((5,8,12),(5,8,12),(0,3,5,-3,-5,6)):
        yield "_".join(map(str,params)),manage(ids,*inputs,*params)


if __name__=="__main__":
    timing(STUDY.parent/"v76",variants)
