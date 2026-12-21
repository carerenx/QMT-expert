# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_fiber_gapfade.py -q
# 回放 python -m backtest.fiber_gapfade，无实盘入口，详见 DayT_v0684_GapFade.md
# 主股80日低位涨80%后峰值回撤17.5%退出，深跌47.5%站回MA6或新高恢复。
# 持有期高开≥3%，10:00较开盘跌≥1%且高于昨收≥1.5%，通过成本和买回资金检查后
# 卖100股，保留100或200股。跌1.5%、涨2%或14:50起买回，未平仓按实际库存隔夜。
from Stragety.MiniQMT_Stragety.core.intraday_cost import choose, fee


def session(b, i, cash, slip, settled, floor):
    if settled<floor+100:
        return []
    opening = b['open'][i]
    prev = b['previous'][i]
    mark = b['mark'][i]
    volume = b['volume'][i]
    if opening[0]<prev*1.03 or mark[29]>opening[0]*.99 or mark[29]<prev*1.015:
        return []
    qty = choose(mark[29],prev,cash,settled-floor,-1,100,min(volume[25:30]))
    if not qty:
        return []
    fills = []
    triggered = False
    for j in range(29,235):
        if fills:
            sale = fills[0][2]
            triggered = triggered or mark[j]<=sale*.985 or mark[j]>=sale*1.02 or j>=229
            if not triggered:
                continue
        elif j!=29:
            break
        side = 1 if fills else -1
        price = round(opening[j+1]+side*slip*.01,2)
        limit = round(mark[j]*(1+side*.003),2)
        if min(volume[j:j+2])<100 or abs(opening[j+1]/prev-1)>=.095 or side*(price-limit)>0:
            continue
        charge = fee(price,qty)
        if cash<qty*price+charge:
            continue
        cash -= qty*price+charge
        fills.append((j+1,qty,price,charge))
        if len(fills)==2:
            break
        qty = -qty
    return fills
