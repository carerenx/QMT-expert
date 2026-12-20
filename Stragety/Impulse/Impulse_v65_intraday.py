# 离线回测：python Stragety/Impulse/Impulse_v65_intraday.py。无实盘入口。见 V64.md。
# 主板前20日成交额中位数≥1亿元，10/11/14点确认回踩或走强，动量>1.05/1.15入场，续持0.93/1.03。
# 无择时或广度55%开35%关，领先20%换股或持有到失效。
from main_core import Market, OUT, Pulse, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v65",Pulse(market).scenarios())
