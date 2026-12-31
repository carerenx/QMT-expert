# -*- coding: utf-8 -*-
# 离线回测（不连接QMT、不下单），项目根目录执行：
# python -m Stragety.RedisQMT.CrossAssetRotation.research.replay --stage train --capital 2500
# 验证段/连续回放：将train改为validation/continuous；没有实盘入口。
# 七ETF跨资产动量/波动比择强，站MA20且20日正收益；每周一10:00确认后次分钟换仓。
# 保留领先者，只有新领先者评分超过旧者25%才换；跌破MA20、4%止损或盈利6%后回撤3%退出。
# 单只、无杠杆、名义风险3%、100股向下取整、最低费用5元；保守按全部T+1。
# 假设、预声明和证据见README.md；尚未完成独立样本验证。
"""Independent low-turnover cross-asset trend strategy; offline research only."""
import math

import pandas as pd

CODES=('159980.SZ','159981.SZ','159985.SZ','518880.SH','513100.SH','513500.SH','159920.SZ')
RISK=.03
HARD_STOP=.04
TRAIL_ARM=.06
TRAIL_GAP=.03


def features(frame):
    result=frame.sort_index().copy()
    returns=result.close.pct_change(fill_method=None)
    result['ma20']=result.close.rolling(20).mean()
    result['mom20']=result.close.pct_change(20,fill_method=None)
    volatility=returns.rolling(20).std()
    result['score']=result.mom20/volatility.replace(0,float('nan'))
    result['eligible']=result.close.gt(result.ma20)&result.mom20.gt(0)&result.amount.rolling(20).mean().ge(3e7)
    return result


def choose(rows,held=None):
    good={code:row for code,row in rows.items() if row.eligible and math.isfinite(row.score)}
    if not good:
        return None
    leader=max(sorted(good),key=lambda code:good[code].score)
    if held in good and good[leader].score<=good[held].score*1.25:
        return held
    return leader


def quantity(capital,cash,price):
    value=min(cash,capital*RISK/HARD_STOP)
    shares=math.floor(value/price/100)*100
    while shares and shares*price+max(5.,shares*price*.0001)>cash:
        shares-=100
    return max(0,shares)


def exit_reason(position,completed_price,eligible):
    position['peak']=max(position['peak'],completed_price)
    if completed_price<=position['entry']*(1-HARD_STOP):
        return 'hard-stop'
    if position['peak']>=position['entry']*(1+TRAIL_ARM) and completed_price<=position['peak']*(1-TRAIL_GAP):
        return 'trailing'
    if not eligible:
        return 'MA20/momentum'
    return ''
