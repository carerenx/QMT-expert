# 离线回测：python Stragety/Impulse/Impulse_v69_rebound.py。无实盘入口。见 V64.md。
# 主板20日广度55%开35%关，10点开盘后涨超3%，相对动量>1.1，续持>0.88。
# 关闭期3/5/10日普跌超3/5/7%，10点选超跌或强股持1至5天，广度恢复即切回。
from main_core import Market, OUT, Rebound, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v69",Rebound(market).scenarios())
