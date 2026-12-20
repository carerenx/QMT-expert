# 离线回测：python Stragety/Impulse/Impulse_v67_open.py。无实盘入口。见 V64.md。
# 主板成交额中位数≥1亿元，广度55%开35%关，9:45至10:30涨2至5%，不限量/放量1.5倍/低于3倍。
# 5/10/20日相对动量>1.05至1.15，续持>0.88至1.03，失效前不主动切换。
from main_core import Market, OUT, Opening, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v67",Opening(market).scenarios())
