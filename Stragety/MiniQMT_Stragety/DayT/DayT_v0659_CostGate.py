# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_cost.py -q
# 研究 python -m backtest.fiber_cost develop 和 python -m backtest.fiber_cost validate
# 无实盘入口，见 DayT_v0659_CostGate.md。周期允许且有昨仓时，09:40—14:30 日内最多一轮。
# 相对开盘涨跌4%或6%后反转1%，100/200股或最小达标手数，目标1.5%至少覆盖三倍摩擦。
# 预留买回资金，避开距昨收8%以上的行情。14:50起尝试平仓，未成交隔夜。

from Stragety.MiniQMT_Stragety.core.intraday_cost import choose, fee, session


RULES = {f'{move}pct_{size}': (move/100,size) for move in (4,6) for size in (100,200,0)}
