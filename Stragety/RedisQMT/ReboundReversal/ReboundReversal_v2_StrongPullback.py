# -*- coding: utf-8 -*-
# 项目根目录运行；本地检查（不连接）：
# python run_bigqmt.py --bridge pipe --strategy Stragety/RedisQMT/ReboundReversal/ReboundReversal_v2_StrongPullback.py --check
# 行情/计划检查（连接，只读，不下单）：同上去掉 --check，追加 --mode check --capital 2500
# 信号监控（不下单）：同上去掉 --check，追加 --mode signal --capital 2500
# 实盘（提交及撤单）：同上去掉 --check，追加 --mode live --capital 2500
# 长期强势个股RSI2回落后修复，分钟等待VWAP回踩再收复；重新站MA20后可升级趋势。
# 风险1%、初次预算100%、最多1只、无杠杆；2R/5日退出及T+1沿用共享执行。
# 本版本未获收益验证，不启动实盘。假设和限制见InnovationResearch_20261117.md。
"""Independent rebound/reversal rules; no historical strategy imports."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STRATEGY = 'REBOUNDV2'
RISK = .01
INITIAL_WEIGHT = 1.
MAX_POSITIONS = 1


def indicators(frame):
    result = frame.sort_index().copy()
    close = result.close
    result['ma20'] = close.rolling(20).mean()
    result['ret10'] = close.pct_change(10, fill_method=None)
    previous = close.shift()
    tr = pd.concat([result.high-result.low, (result.high-previous).abs(), (result.low-previous).abs()], axis=1).max(axis=1)
    result['atr'] = tr.rolling(14).mean()
    result['amount20'] = result.amount.rolling(20).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=.5, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=.5, adjust=False).mean()
    rsi = 100*gain/(gain+loss).replace(0, float('nan'))
    ma120 = close.rolling(120).mean()
    strong = close.gt(ma120) & ma120.gt(ma120.shift(10)) & close.pct_change(60, fill_method=None).gt(0)
    result['rebound'] = strong & rsi.shift().lt(20) & close.gt(previous) & result.amount.ge(result.amount.shift().rolling(20).mean()*.8)
    result['reversal'] = strong & close.gt(result.ma20) & previous.le(result.ma20.shift()) & result.ma20.gt(result.ma20.shift(3))
    result['structure_low'] = result.low.rolling(3).min()
    return result


def market_gate(benchmark, breadth):
    return breadth.ge(.15) & benchmark.close.ge(benchmark.close.shift().rolling(10).min()*.97)


def minute_trigger(bars):
    if len(bars) < 16 or bars.volume.sum() <= 0:
        return False
    row = bars.iloc[-1]
    previous = bars.iloc[:-1]
    vwap = previous.amount.sum()/(previous.volume.sum()*100.)
    return bool(previous.low.tail(3).min() <= vwap and row.close > vwap
                and row.close > previous.high.tail(3).max()
                and row.volume >= previous.volume.tail(5).mean())


def size_order(equity, available, price, stop, budget, held=0):
    distance = price - stop
    if not (math.isfinite(price) and math.isfinite(stop) and 0 < distance <= price * .05):
        return 0
    risk_quantity = max(0, math.floor((equity * RISK / distance - held) / 100) * 100)
    quantity = min(risk_quantity, math.floor(min(budget, available) / price / 100) * 100)
    while quantity and quantity * price + max(5., quantity * price * .00076) > min(budget, available):
        quantity -= 100
    return max(0, quantity)


def update_position(position, history):
    """Process completed days once, retain immutable initial risk and mode."""
    pending = history.loc[history.index > position.get('processed', position['entry_date'])]
    for date, row in pending.iterrows():
        position['age'] += 1
        if row.reversal and row.ret10 > row.benchmark_ret10:
            position['mode'] = 'trend'
        position['peak'] = max(position['peak'], float(row.close))
        if position['mode'] == 'trend':
            position['stop'] = max(position['stop'], position['peak'] - 2 * float(row.atr))
            position['retest'] |= bool(row.low <= row.ma20 <= row.close)
        reason = ''
        if row.close <= position['stop']:
            reason = 'stop'
        elif position['mode'] == 'rebound' and row.close >= position['entry'] + 2 * position['initial_r']:
            reason = '2R'
        elif position['mode'] == 'rebound' and position['age'] >= 5:
            reason = 'expiry'
        elif position['mode'] == 'trend' and bool(row.below20_twice):
            reason = 'MA20'
        position['processed'] = str(date)
        if reason:
            position['exit_reason'] = reason
            break


def main(argv=None):
    from Stragety.RedisQMT.ReboundReversal.core.runtime import run
    return run(sys.modules[__name__], argv)


if __name__ == '__main__':
    raise SystemExit(main())
