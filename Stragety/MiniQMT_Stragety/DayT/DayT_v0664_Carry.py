# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_carry.py -q
# 离线回测 python -m backtest.fiber_carry develop 和 python -m backtest.fiber_carry validate
# 无实盘入口，详见 DayT_v0664_Carry.md。周期持仓优先，09:40—14:30 冲高4%回落1%卖一手，留一手。
# 近20日收益标准差限于1.5%—4%作买回目标，卖后涨3%或到期14:50起尝试追回。
# 比较0/1/3/5日，未平不加仓，周期清仓时取消买回。

import numpy as np
from Stragety.MiniQMT_Stragety.core.intraday_cost import choose, fee


class Carry:
    def __init__(self, bars, horizon, admission=None):
        self.admission = admission
        self.blocked = 0
        self.shortfalls = set()
        self.horizon = horizon
        self.pending = False
        self.rounds = []
        self.targets = bars['history'].pct_change().rolling(20).std().clip(.015,.04).to_numpy()[59:]

    def finish(self,b,i,minute,price,cost,reason):
        lost = self.dividends*100
        net = 100*(self.sale-price)-self.sale_fee-cost-lost
        self.rounds.append(dict(sold=b['days'][self.start],end=b['days'][i],days=i-self.start,
                                sell_minute=self.minute,end_minute=minute,sale=self.sale,exit_price=price,
                                sell_fee=self.sale_fee,buy_fee=cost,lost_div=lost,reason=reason,net=net))
        self.pending = False

    def morning(self,b,i,invested):
        if self.pending:
            self.dividends += b['div'][i]
            if not invested:
                self.finish(b,i,4,b['mark'][i,4],0.,'cycle_mark')

    def session(self,b,i,cash,slip,settled):
        prices = b['mark'][i]
        opens = b['open'][i]
        volume = b['volume'][i]
        prev = b['previous'][i]
        fills = []
        first = 9
        if not self.pending:
            if settled<200:
                return []
            peak = np.maximum.accumulate(prices[:210])
            triggers = np.flatnonzero((peak[9:]>=opens[0]*1.04)&(prices[9:210]<=peak[9:]*.99))
            if not len(triggers):
                return []
            first += int(triggers[0])
            if not choose(prices[first],prev,cash,settled,-1,100,min(volume[first-4:first+1])):
                return []
            if self.admission and not self.admission(prices[first],prev,cash):
                self.blocked += 1
                return []
        for j in range(first,235):
            if not self.pending:
                if j!=first:
                    break
                side = -1
            else:
                side = 1
                effective = prices[j]+self.dividends
                if effective>=self.sale*1.03:
                    self.forced = 'stop'
                if not self.forced and (i>self.due or (i==self.due and j>=229)):
                    self.forced = 'expiry'
                if not self.forced and effective>self.sale*(1-self.targets[self.start]):
                    continue
            if min(volume[j],volume[j+1])<100 or abs(opens[j+1]/prev-1)>=.095:
                continue
            price = round(float(opens[j+1])+side*.01*slip,2)
            if side*(price-round(float(prices[j])*(1+side*.003),2))>0:
                continue
            cost = fee(price,100*side)
            if cash<side*100*price+cost:
                if self.pending:
                    self.shortfalls.add(self.start)
                continue
            cash -= side*100*price+cost
            fills.append((j+1,side*100,price,cost))
            if self.pending:
                self.finish(b,i,j+1,price,cost,self.forced or 'target')
                break
            self.sale = price
            self.sale_fee = cost
            self.minute = j+1
            self.dividends = 0.
            self.start = i
            self.due = i+self.horizon
            self.forced = ''
            self.pending = True
        return fills
