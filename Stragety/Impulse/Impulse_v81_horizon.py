# 离线回测：python Stragety/Impulse/Impulse_v81_horizon.py。无实盘。详见 V73.md。
# 510300前9日至10点跌3至5%选20日高波动前五持6至15天，前2日至10点涨1.5至2.5%选滞后强股持2至5天。
from itertools import product
from breadth_core import STUDY, baskets, horizon, read, sweep, market, MarketSignals, replay


def variants(f):
    d = read(f)
    groups = baskets(f)
    for params in product((3,4,5),(6,8,10,12,15),(1.5,2,2.5),(2,3,4,5)):
        yield "_".join(map(str,params)),horizon(d,groups,*params)


if __name__=="__main__":
    table = sweep("v81",variants,pools="ABCD")
    top = table.head(10).index
    def selected(f):
        for key,plan in variants(f):
            if key in top:
                yield key,plan
    sweep("v81/shift",selected,(25,29,30,31,35),"ABCD")
