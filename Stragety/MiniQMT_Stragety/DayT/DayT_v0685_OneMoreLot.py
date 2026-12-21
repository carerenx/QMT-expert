# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_fiber_onemore.py -q
# 回放 python -m backtest.fiber_onemore，无实盘入口，详见 DayT_v0685_OneMoreLot.md
# 从80日低位涨80%后峰值回撤17.5%退出，深跌47.5%站回MA6或新高恢复。
# 09:35原交易优先。仍持仓且09:36现金不足一手，至14:50首次可负担且有容量时
# 尝试补100股，限价上浮0.3%，次分钟开盘撮合，未成交不再试。
import numpy as np

from Stragety.MiniQMT_Stragety.core.intraday_cost import fee


def session(b,i,cash,slip,settled,confirm=None):
    mark = b['mark'][i]
    volume = b['volume'][i]
    cap = (cash-5)/(100*1.00026)
    if cap<b['previous'][i]*.905-.01 or volume[5]<=0 or np.round(mark[5]*1.003,2)<=cap:
        return []
    limits = np.round(mark[6:230]*1.003,2)
    eligible = np.flatnonzero((limits<=cap)&(volume[6:230]>=100))
    if not len(eligible):
        return []
    k = int(eligible[0]) if confirm is None else confirm(mark[6:230],eligible)
    if k is None:
        return []
    minute = k+7
    opening = b['open'][i,minute]
    price = np.round(opening+slip*.01,2)
    if volume[minute]<100 or abs(opening/b['previous'][i]-1)>=.095 or price>limits[k]:
        return []
    charge = fee(price,100)
    return [(minute,100,price,charge)] if price*100+charge<=cash else []
