# 离线回测：python Stragety/Impulse/Impulse_v78_switch.py。无实盘。见 V73.md。
# 510300前5日至10点涨2%追随动量，或2/10日跌2/4%后开盘回升按成交额、修复等选股，主板3/5只持5/8/12日。
from itertools import product
from regime_core import exit_inputs, registry, sweep, two_leg


def variants(f):
    ranks = registry(f)
    signals = exit_inputs(f)
    for hot,cold,life,days,n in product(("recent","beta","gap","resilient"),("size","drive","volatile"),(5,8,12),(5,8,12),(3,5)):
        name = f"{hot}_{cold}_{life}_{days}_{n}"
        yield name,two_leg(ranks[hot],ranks[cold],signals[0],signals[1],life,days,n)


if __name__=="__main__":
    sweep("v78",variants,(25,29,30,31,35))
