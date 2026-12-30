# 离线检查 python -m pytest -q tests/test_fiber_account_rebuild.py
# 离线回测 python -m backtest.fiber_account_rebuild，无实盘入口。详见 DayT_v0716_AccountResearch.md。
# 仅用上日及更早的调整收盘，次日 09:35 按现金和整手下单，限价 ±0.3%，09:36 撮合。
# 收盘高于 MA60、MA20 高于 MA60 各占半仓，日更目标 0%、50% 或 100%。


def targets(history, start):
    slow = history.rolling(60).mean()
    fast = history.rolling(20).mean()
    weight = .5 * (history > slow) + .5 * (fast > slow)
    return weight.to_numpy()[59+start:]
