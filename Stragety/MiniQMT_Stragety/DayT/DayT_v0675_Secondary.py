# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_secondary.py -q
# 离线回测 python -m backtest.fiber_secondary collect 后同模块 study、recent、fresh、audit、report、sensitivity
# 无实盘入口，详见 DayT_v0675_Secondary.md。主股80日低点涨80%后回落17.5%退出，
# 深跌47.5%站回MA6或创新高恢复。实际空仓后中国银行昨收≥MA20且20日波动≤2%
# 用现金50%或100%买一次，主股恢复时卖出。副股09:31信号次分钟成交，主股09:35决策。
from Stragety.MiniQMT_Stragety.core.intraday_cost import fee


class Secondary:
    def __init__(self, bank, fraction):
        self.bank = bank
        self.fraction = fraction
        self.shares = 0
        self.orders = []
        self.blocked = 0
        self.income = 0.

    def session(self, i, cash, primary, target, slip):
        b = self.bank
        dividend = self.shares*b['div'][i]
        self.income += dividend
        cash += dividend
        prior = cash
        held = self.shares
        buy = not target and not primary and not held and b['eligible'][i]
        sell = target and held>0
        charge = 0.
        if buy or sell:
            side = 1 if buy else -1
            limit = round(float(b['mark'][i,0])*(1+side*.003),2)
            size = int(max(0.,cash*self.fraction-5)/(limit*100*1.00026))*100 if buy else held
            capacity = int(min(b['volume'][i,:2])//100)*100
            qty = side*min(size,capacity)
            opening = b['open'][i,1]
            price = round(float(opening)+side*.01*slip,2)
            if qty and abs(opening/b['previous'][i]-1)<.095 and side*(price-limit)<=0:
                charge = fee(price,qty)
                cash -= qty*price+charge
                self.shares += qty
                assert cash>=0 and self.shares>=0
                self.orders.append(dict(day=b['days'][i],qty=qty,price=price,fee=charge,cash=cash,held=self.shares))
            if sell and self.shares:
                self.blocked += 1
        # Main ledger uses post-fill cash. Undo that change for the 09:31 mark.
        marks = self.shares*b['mark'][i]
        marks[0] = held*b['mark'][i,0]+prior-cash
        return cash,marks,charge
