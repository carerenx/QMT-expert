# 离线检查 python -m pytest -q tests/test_fiber_account_rebuild.py
# 离线回测 python -m backtest.fiber_account_rebuild，无实盘入口。详见 DayT_v0716_AccountResearch.md。
# 仅用上日及更早的调整收盘，次日 09:35 按现金和整手下单，限价 ±0.3%，09:36 撮合。
# 首日及每 20 个交易日调整，仓位为 25% 除以近 20 日日收益年化波动率，最多满仓，其他日不交易。
import numpy as np


def targets(history, start):
    risk = history.pct_change().rolling(20).std().to_numpy()[59+start:] * np.sqrt(242)
    weight = np.full(len(risk), np.nan)
    weight[::20] = .25 / np.maximum(.25, risk[::20])
    return weight
