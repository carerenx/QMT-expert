# 离线回测：python Stragety/Impulse/Impulse_v68_regime.py。无实盘入口。见 V64.md。
# 主板成交额中位数≥1亿元，10点开盘后涨超3%，相对动量>1.10，续持>0.75至0.98。
# 市场广度按10至60日均线计算，45%至65%开仓，20%至40%退出。
from main_core import Market, OUT, Regime, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v68",Regime(market).scenarios())
