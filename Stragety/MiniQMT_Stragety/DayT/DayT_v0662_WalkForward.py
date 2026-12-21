# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_walk.py -q
# 研究 python -m backtest.fiber_walk，无实盘入口，见 DayT_v0662_WalkForward.md
# 09:41—14:40 按交易小时分段，10分钟涨跌达到过去20日典型波动1.5倍且至少0.5%后反向一手。
# 每月以此前120日扣费滑点后的均值减标准误选一项，至少20笔且得分为正。周期持仓优先。
# 成交15分钟后尝试还原，最迟14:55发单，未闭合隔夜。

import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.core.intraday_cost import execute

RULES = {'walk': ()}
WINDOWS = ((10,60),(60,120),(120,180),(180,220))


def triggers(b):
    prices = b['mark']
    moves = prices[:,10:]/prices[:,:-10]-1
    typical = pd.Series(np.median(abs(moves),axis=1))
    threshold = (typical.shift().rolling(20).median()*1.5).clip(lower=.005)
    starts = []
    for first,end in WINDOWS:
        segment = moves[:,first-10:end-10]
        for side in (-1,1):
            mask = -side*segment >= threshold.to_numpy()[:,None]
            starts.append(np.where(mask.any(axis=1),first+mask.argmax(axis=1),-1))
    return np.array(starts).T


def select(days,returns):
    choice = np.full(len(days),-1)
    for i,day in enumerate(days):
        if i<140:
            continue
        if day[:6]==days[i-1][:6]:
            choice[i] = choice[i-1]
            continue
        best = 0.
        for k,series in enumerate(returns[i-120:i].T):
            valid = series[np.isfinite(series)]
            if len(valid)<20:
                continue
            score = valid.mean()-valid.std(ddof=1)/np.sqrt(len(valid))
            if score>best:
                best = score
                choice[i] = k
    return choice


def prepare(b):
    starts = triggers(b)
    returns = np.full(starts.shape,np.nan)
    for i,k in zip(*np.where(starts>=0)):
        fills = execute(b,i,starts[i,k],1 if k%2 else -1,np.inf,1)
        if fills:
            pnl = sum(q*(b['mark'][i,-1]-p)-f for _,q,p,f in fills)
            returns[i,k] = pnl/(100*fills[0][2])
    b['starts'] = starts
    b['choices'] = select(b['days'],returns)
    b['events'] = returns


def session(b,i,cash,slip,settled):
    k = b['choices'][i]
    if k<0 or settled<100:
        return []
    return execute(b,i,b['starts'][i,k],1 if k%2 else -1,cash,slip)
