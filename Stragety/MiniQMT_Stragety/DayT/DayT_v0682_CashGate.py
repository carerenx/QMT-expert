# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_v0628_qmt_replay.py -q
# 离线回放 python -m backtest.fiber_lastlot gate，详见 DayT_v0682_CashGate.md，无实盘入口
# 反T保留一手，卖出前要求可用现金覆盖计划股数上涨10%的差价及买卖费用。
# 跨日若只剩100股，每天09:35按报价上浮0.3%尝试补至200股，恢复次日重启做T。
from Stragety.MiniQMT_Stragety.core.intraday_cost import fee


def can_restore(price, shares, cash):
    buy = round(price*1.10,2)
    return cash >= (buy-price)*shares + fee(price,-shares) + fee(buy,shares)
