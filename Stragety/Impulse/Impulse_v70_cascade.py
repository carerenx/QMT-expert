# 离线回测：python Stragety/Impulse/Impulse_v70_cascade.py。无实盘入口。见 V64.md。
# 主板广度55%开35%关，10点涨超3%且相对动量>1.1，续持>0.88。
# 关闭期3/5/10/20日普跌3/4/5/8%，一或两个信号达标，选超跌股持3至10天，开启后主规则接管。
from main_core import Market, OUT, Cascade, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v70",Cascade(market).scenarios())
