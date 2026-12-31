# -*- coding: utf-8 -*-
# 项目根目录运行；本地检查（不连接）：
# python run_bigqmt.py --bridge pipe --strategy Stragety/RedisQMT/ReboundReversal/ReboundReversal_v1_Confirmation.py --check
# 行情/计划检查（连接，只读，不下单）：同上去掉 --check，追加 --mode check --capital 2500
# 信号监控（不下单）：同上去掉 --check，追加 --mode signal --capital 2500
# 实盘（提交及撤单）：同上去掉 --check，追加 --mode live --capital 2500
# 中证500：回撤12%后止跌放量试探；连续两日站MA20、MA20上行及更高低点确认反转。
# 市场须止跌且MA20广度3日改善5个百分点；09:45—14:30分钟突破/VWAP/1.5倍量确认。
# 反弹半预算、2R/5日退出；反转2ATR跟踪/两日破MA20退出；止损距离<=5%，风险预算0.5%。
# 最多1只，资金<=3000不加仓；较大资金仅反转后回踩再突破加一次。详见README.md。
"""Independent rebound/reversal rules; no historical strategy imports."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STRATEGY = 'REBOUNDV1'
RISK = .005
INITIAL_WEIGHT = .5
MAX_POSITIONS = 1


def indicators(frame):
    """Each row uses information available at that day's close only."""
    result = frame.sort_index().copy()
    close = result.close
    result['ma20'] = close.rolling(20).mean()
    result['ret10'] = close.pct_change(10, fill_method=None)
    previous = close.shift()
    tr = pd.concat([result.high - result.low, (result.high - previous).abs(),
                    (result.low - previous).abs()], axis=1).max(axis=1)
    result['atr'] = tr.rolling(14).mean()
    result['amount20'] = result.amount.rolling(20).mean()
    result['rebound'] = (close.div(close.rolling(20).max()).le(.88)
        & result.low.rolling(2).min().gt(result.low.shift(2).rolling(5).min())
        & close.gt(result.high.shift().rolling(3).max())
        & result.amount.ge(result.amount.shift().rolling(20).mean() * 1.3))
    result['reversal'] = (close.gt(result.ma20) & close.shift().gt(result.ma20.shift())
        & result.ma20.gt(result.ma20.shift(5))
        & result.low.rolling(5).min().gt(result.low.shift(5).rolling(5).min())
        & result.amount.rolling(5).mean().ge(result.amount.shift(5).rolling(20).mean()))
    result['structure_low'] = result.low.rolling(7).min()
    return result


def market_gate(benchmark, breadth):
    close = benchmark.close
    prior_low = close.shift(2).rolling(5).min()
    stable = close.rolling(2).min().ge(prior_low)
    return stable & breadth.sub(breadth.shift(3)).ge(.05 - 1e-12)


def minute_trigger(bars):
    if len(bars) < 16:
        return False
    row = bars.iloc[-1]
    previous = bars.iloc[-16:-1]
    volume = bars.volume.sum()
    if volume <= 0:
        return False
    # QMT volume is in lots; amount is in yuan.
    vwap = bars.amount.sum() / (volume * 100.)
    return bool(row.close > vwap and row.close > previous.high.max()
                and row.volume >= previous.volume.mean() * 1.5)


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
