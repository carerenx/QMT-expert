# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_choice.py -q
# 离线回测 python -m backtest.fiber_choice release，无实盘入口。详见 DayT_v0678_EarlyRelease.md
# 主股从80日低位涨80%后峰值回撤17.5%退出，深跌47.5%站回MA6或新高恢复。
# 空仓时中行昨收≥MA20且20日波动≤2%用现金50%或100%买一次。
# 主股昨收≥旧峰95%或≤55%时提前卖中行，直到主股恢复前禁止再买。


class EarlyRelease:
    def __init__(self):
        self.locked = False

    def exit_bank(self, target, close, peak):
        if target:
            self.locked = False
            return True
        if peak > 0 and (close >= .95*peak or close <= .55*peak):
            self.locked = True
        return self.locked
