# 离线回测：python Stragety/Impulse/Impulse_v77_beta.py。无实盘。见 V73.md。
# 510300前5日至10点涨2%或2/10日跌2/4%后开盘回升，主板成交额、贝塔、反转等前三只持5/8/12日。
from regime_core import MarketSignals, sweep


if __name__=="__main__":
    sweep("v77",MarketSignals.variants)
