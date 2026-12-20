# 离线回测：python Stragety/Impulse/Impulse_v66_breakout.py。无实盘入口。见 V64.md。
# 主板成交额中位数≥1亿元，10/11点开盘后涨超0至3%，相对动量>1.05至1.15入场。
# 广度55%开35%关，续持>0.93，可按20日高点回撤10/15/25%退出。
from main_core import Market, OUT, Breakout, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v66",Breakout(market).scenarios())
