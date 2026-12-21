# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_history.py -q
# 离线回放 python -m backtest.fiber_history replay，无实盘入口，见 DayT_v0658_Intraday.md
# 周期允许持仓且有可卖底仓时，09:40至14:30相对开盘涨跌4%后反转1%做一手反T或正T。
# 成交后价差1.5%或14:50起尝试平仓，未平仓按真实股数隔夜，周期退出优先。

import numpy as np


def session(b, i, cash, slip):
    mark = b['mark'][i]
    opening = b['open'][i]
    volume = b['volume'][i]
    peak = np.maximum.accumulate(mark[:210])
    low = np.minimum.accumulate(mark[:210])
    reverse = (peak >= opening[0]*1.04) & (mark[:210] <= peak*.99)
    forward = (low <= opening[0]*.96) & (mark[:210] >= low*1.01)
    hits = np.flatnonzero((reverse ^ forward)[9:])
    if not len(hits):
        return []
    start = int(hits[0])+9
    qty = -100 if reverse[start] else 100
    fills = []
    for j in range(start,235):
        if not fills and j != start:
            break
        if fills and j<229 and (mark[j]/fills[0][2]-1)*np.sign(qty)>-.015:
            continue
        if min(volume[j],volume[j+1]) < 100 or abs(opening[j+1]/b['previous'][i]-1)>=.095:
            continue
        side = 1 if qty>0 else -1
        price = round(opening[j+1]+side*.01*slip,2)
        if side*(price-round(mark[j]*(1+side*.003),2))>0:
            continue
        value = price*100
        fee = max(5.,value*.00025)+value*(.00001 if qty>0 else .00051)
        if cash < qty*price+fee:
            continue
        cash -= qty*price+fee
        fills.append((j+1,qty,price,fee))
        if len(fills)==2:
            break
        qty = -qty
    return fills
