# -*- coding: utf-8 -*-
# 项目根目录运行；本地检查（不连接）：
# python run_bigqmt.py --bridge pipe --strategy Stragety/RedisQMT/ReboundReversal/ReboundReversal_v3_PanicReclaim.py --check
# 行情/计划检查（连接，只读，不下单）：同上去掉 --check，追加 --mode check --capital 2500
# 信号监控（不下单）：同上去掉 --check，追加 --mode signal --capital 2500
# 实盘（提交及撤单）：同上去掉 --check，追加 --mode live --capital 2500
# 前5日急跌8%后收复前日高点、收在当日区间上30%；分钟等待低点抬高及VWAP收复。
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

STRATEGY = 'REBOUNDV3'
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
    panic = close.pct_change(5, fill_method=None).shift().le(-.08)
    recovery = (close-result.low)/(result.high-result.low).replace(0,float('nan'))
    result['rebound'] = panic & close.gt(result.high.shift()) & recovery.ge(.7) & result.amount.ge(result.amount.shift().rolling(20).mean())
    result['reversal'] = False
    result['structure_low'] = result.low.rolling(5).min()
    return result


def market_gate(benchmark, breadth):
    return breadth.diff().ge(.03-1e-12)


def minute_trigger(bars):
    if len(bars) < 21 or bars.volume.sum() <= 0:
        return False
    row = bars.iloc[-1]
    previous = bars.iloc[:-1]
    vwap = bars.amount.sum()/(bars.volume.sum()*100.)
    return bool(previous.low.tail(5).min() > previous.low.iloc[-20:-5].min()
                and row.close > vwap and row.close > previous.high.tail(5).max()
                and row.volume >= previous.volume.tail(5).mean()*1.5)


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
