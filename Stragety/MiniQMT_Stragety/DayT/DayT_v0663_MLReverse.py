# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_ml.py -q，研究 python -m backtest.fiber_ml
# 无实盘入口，见 DayT_v0663_MLReverse.md。周期允许时每天至多一轮，10分钟涨1%后评估200股反T。
# 每月用此前12个月岭回归，预测滑点后价差覆盖费用且再涨2%风险评分低于20%才卖。
# 次分钟限价±0.3%，15分钟后还原，14:55最后尝试。未成交按实有仓位隔夜。

import numpy as np
import pandas as pd
from Stragety.MiniQMT_Stragety.core.intraday_cost import execute, fee

FEATURES = ['r1','r3','r10','vol','flow','avg_gap','relative','market','clock',
            'yesterday','trend','range','price_log']
RULES = {'ml': ()}


def candidates(b, market):
    price = b['mark']
    moves = price[:,10:220]/price[:,:210]-1
    for first in range(0,210,30):
        mask = moves[:,first:first+30]>=.01
        for i in np.flatnonzero(mask.any(axis=1)):
            j = first+10+mask[i].argmax()
            p = price[i,:j+1]
            v = b['volume'][i,:j+1]
            quote = p[-1]
            if not np.isfinite(market[i,j]) or v[-1]<=0 or abs(quote/b['previous'][i]-1)>=.08:
                continue
            close = b['history'].values
            k = i+59
            yield i,j,[quote/p[-2]-1,quote/p[-4]-1,quote/p[-11]-1,
                       np.std(np.diff(p[-11:])/p[-11:-1]),np.log1p(v[-3:].mean()/max(v.mean(),1)),
                       quote/np.average(p,weights=v)-1,quote/b['open'][i,0]-1-market[i,j],
                       market[i,j],j/240,close[k]/close[k-1]-1,close[k]/close[k-20]-1,
                       p.max()/p.min()-1,np.log(quote)]


def train_predict(frame):
    result = frame.copy()
    result[['edge','risk']] = np.nan
    months = pd.PeriodIndex(frame.day.str[:6],freq='M').asi8
    x = frame[FEATURES].to_numpy()
    y = frame[['gross','jump']].to_numpy()
    for month in np.unique(months):
        train = (months<month)&(months>=month-12)&frame.pool.to_numpy()&np.isfinite(y[:,0])
        if train.sum()<500 or len(np.unique(months[train]))<6:
            continue
        current = months==month
        center = x[train].mean(axis=0)
        scale = x[train].std(axis=0).clip(1e-8)
        z = ((x[train]-center)/scale).clip(-5,5)
        base = y[train].mean(axis=0)
        weights = np.linalg.solve(z.T@z+np.eye(z.shape[1])*len(z)*.05,z.T@(y[train]-base))
        prediction = ((x[current]-center)/scale).clip(-5,5)@weights+base
        result.loc[current,'edge'] = prediction[:,0]-frame.loc[current,'cost']
        result.loc[current,'risk'] = prediction[:,1].clip(0,1)
    return result


def session(b,i,cash,slip,settled):
    start = b['signal'][i]
    if settled<200 or start<0:
        return []
    return execute(b,i,start,-1,cash,slip,200)
