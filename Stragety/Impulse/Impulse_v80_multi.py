# 离线回测：python Stragety/Impulse/Impulse_v80_multi.py。无实盘。详见 V73.md。
# 10点，510300前9/4日至今跌4/3%或主板上涨占比超80%持10日，短涨2%持3日。
# 主板按波动、贝塔或超跌排序取5/8只。依次优先，持满再切换。
from itertools import product
import numpy as np
from breadth_core import read, baskets, basic_gates, sequence, sweep, layers


def variants(f):
    d = read(f)
    groups = baskets(f)
    for style in ("same","beta","leader","dip","mix","change"):
        ids = layers(groups,style)
        for mode in ("long","both","short"):
            signals = basic_gates(d,mode)
            for kinds,n in product(("111","110","101"),(5,8)):
                active = signals & np.array([v=="1" for v in kinds])[:,None]
                key = f"{style}_{mode}_{kinds}_{n}"
                yield key,sequence(active,ids,np.array([10,10,3]),n)


if __name__=="__main__":
    sweep("v80",variants,(25,29,30,31,35),"ABCD")
