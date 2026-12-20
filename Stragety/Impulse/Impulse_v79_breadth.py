# 离线研究：python Stragety/Impulse/Impulse_v79_breadth.py。无实盘。见 V73.md。
# 四个开发池计算10点涨跌、上涨家数比例，指数或市场中位数升跌1%至4%、广度80/20%等触发。
# 主板按流动性、贝塔或价格表现等选8只持3/6/10天，逐分钟均价成交。
from breadth_core import baseline, make_signals, sweep


if __name__=="__main__":
    make_signals()
    sweep("v79",baseline,pools="ABCD")
