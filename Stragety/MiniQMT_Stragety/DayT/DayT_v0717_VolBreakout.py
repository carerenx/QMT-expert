# 离线检查 python -m pytest -q tests/test_fiber_account_rebuild.py
# 离线回测 python -m backtest.fiber_account_rebuild，无实盘入口。详见 DayT_v0716_AccountResearch.md。
# 仅用上日及更早的调整收盘，次日 09:35 按现金和整手下单，限价 ±0.3%，09:36 撮合。
# 突破此前 20 日最高收盘时满仓，从峰值回落至少 4 倍近 20 日日收益标准差时退出，重新等待突破。
import numpy as np


def targets(history, start):
    offset = 59 + start
    high = history.shift(1).rolling(20).max().to_numpy()[offset:]
    risk = history.pct_change().rolling(20).std().to_numpy()[offset:]
    prices = history.to_numpy()[offset:]
    weight = np.zeros(len(prices))
    peak = 0.
    for i, price in enumerate(prices):
        if peak:
            peak = max(peak, price)
            if price < peak and price <= peak * (1 - 4 * risk[i]):
                peak = 0.
        elif price > high[i]:
            peak = price
        weight[i] = float(peak > 0)
    return weight
