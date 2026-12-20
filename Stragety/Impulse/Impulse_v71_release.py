# 离线回测：python Stragety/Impulse/Impulse_v71_release.py。无实盘入口。见 V64.md。
# 主板广度55%开35%关，10点涨超3%且相对动量>1.1，续持>0.88。
# 关闭期3日普跌3%或10日跌5%，选5日超跌修复股持5至12日，信号价涨5/10/15%止盈或无止盈。
from main_core import Market, OUT, Release, search


if __name__=="__main__":
    market = Market()
    search(market,OUT.parent/"v71",Release(market).scenarios())
