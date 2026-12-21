# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_fiber_onemore.py -q
# 离线回放 python -m backtest.fiber_onemore rebound，详见 DayT_v0686_LotRebound.md，无实盘入口
# 主股80日低位涨80%后回撤17.5%退出，深跌47.5%站回MA6或新高恢复。
# 09:36持仓且现金不足一手。首次可负担后从低点反弹0.5%，仍够一手才买，
# 至14:50一次机会，限价上浮0.3%，次分钟开盘成交。
import numpy as np


def confirmed(mark, eligible):
    if not len(eligible):
        return None
    start = eligible[0]
    low = np.minimum.accumulate(mark[start:])
    hits = eligible[mark[eligible]>=low[eligible-start]*1.005]
    return int(hits[0]) if len(hits) else None
