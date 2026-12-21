# -*- coding: utf-8 -*-
# 离线信号 python -m backtest.fiber_sell signals，回放 python -m backtest.fiber_sell replay
# 检查 python -m pytest tests/test_fiber_sell.py -q，无实盘入口。详见 DayT_v0661_SellFilter.md
# 周期允许时09:40—14:30开盘偏离4%反转1%，200股，目标1.5%覆盖三倍摩擦，14:50起平仓。
# 反T首信号按缩量、偏离均价1%、动量衰减、二次冲高失败、强于指数3%或两项共振过滤。

import numpy as np
from Stragety.MiniQMT_Stragety.core import intraday_cost

RULES = {k:(k,) for k in ['volume','mean','slow','second','relative','vote']}


def flags(b,i,j):
    price = b['mark'][i,:j+1]
    volume = b['volume'][i,:j+1]
    top = int(price.argmax())
    earlier = price[:max(0,top-3)]
    divergence = False
    if len(earlier):
        old = int(earlier.argmax())
        divergence = (old>=2 and price[top]>price[old] and
                      volume[top-2:top+1].sum()<volume[old-2:old+1].sum())
    above = volume.sum()>0 and price[-1] >= np.average(price,weights=volume)*1.01
    slower = price[-1]/price[-4] < price[-4]/price[-7] and price[-1]<price[-4]
    second = any(price[k-1]<price[k]<price[top] and price[k]>=price[top]*.995
                 and price[k]>price[k+1] for k in range(top+3,j))
    relative = price[-1]/b['open'][i,0]-1 >= b['market'][i,j]+.03
    result = dict(volume=divergence,mean=above,slow=slower,second=second,relative=relative)
    result['vote'] = np.isfinite(b['market'][i,j]) and sum(result.values())>=2
    return result


def session(b,i,cash,slip,settled,rule):
    return intraday_cost.session(b,i,cash,slip,settled,.04,200,
                                 sell_filter=lambda b,i,j: flags(b,i,j)[rule])
