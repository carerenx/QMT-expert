# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_choice.py -q
# 离线回测 python -m backtest.fiber_choice reserve，无实盘入口，详见 DayT_v0677_OneLot.md
# 主股80日低点涨80%后峰值回撤17.5%退出，深跌47.5%站回MA6或新高恢复。
# 空仓且中国银行昨收≥MA20、20日波动≤2%时，按09:31主股报价上浮10%留一手含费款，
# 剩余现金尝试买入中国银行，主股恢复时先卖副股。无盘中补足。
from Stragety.MiniQMT_Stragety.core.intraday_cost import fee


def allocation(cash, quote):
    price = round(float(quote)*1.10,2)
    reserved = 100*price+fee(price,100)
    return max(0.,cash-reserved)/cash if cash>0 else 0.
