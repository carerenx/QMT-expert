# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_reserve.py -q
# 离线回测 python -m backtest.fiber_reserve develop 后 python -m backtest.fiber_reserve validate
# 无实盘入口，详见 DayT_v0665_Reserve.md。周期退出优先，冲高4%回落1%卖一手，至少留一手。
# 卖出限价净款加现金须覆盖昨收连续上浮10%两次或三次的一手含费买回款。
# 20日波动目标1.5%—4%，涨3%或次日14:50起追回。
from Stragety.MiniQMT_Stragety.core.intraday_cost import fee


def admits(quote, previous, cash, *, steps):
    limit = round(float(quote)*.997, 2)
    balance = cash + 100*limit - fee(limit, -100)
    cap = float(previous)
    for _ in range(steps):
        cap = round(cap*1.10, 2)
    return balance >= 100*cap + fee(cap, 100)
