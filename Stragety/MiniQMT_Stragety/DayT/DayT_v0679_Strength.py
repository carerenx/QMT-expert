# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_choice.py -q
# 离线回测 python -m backtest.fiber_choice universe 后同模块 strength、strength_report
# 无实盘入口，详见 DayT_v0679_Strength.md。主股从80日低位涨80%后峰值回撤17.5%退出，
# 深跌47.5%站回MA6或新高恢复。空仓时从非银行池排除主股，昨收≥MA20且20日波动≤2%
# 中选20日涨幅最高者或波动最低者。09:31用现金50%买一次，不中途切换，主股恢复时卖出。
import numpy as np


def rankings(pool):
    # With no eligible candidate, the first leg also fails its own entry check.
    momentum = np.stack([np.where(b['eligible'],b['momentum'],-np.inf) for b in pool.values()])
    risk = np.stack([np.where(b['eligible'],b['risk'],np.inf) for b in pool.values()])
    return {'strong':momentum.argmax(axis=0),'quiet':risk.argmin(axis=0)}
