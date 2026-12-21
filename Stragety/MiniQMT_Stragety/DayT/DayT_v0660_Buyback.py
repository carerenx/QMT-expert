# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_buyback.py -q
# 离线回测 python -m backtest.fiber_buyback develop / validate / high / fiber，详见 DayT_v0660_Buyback.md
# 无实盘入口。周期持仓时开盘涨跌4%反转1%，200股，目标1.5%覆盖三倍摩擦，预留买回款。
# 反T可选卖后涨1%止损、14:00起目标0.5%且14:40强制尝试、20日涨20%禁卖或全部启用。
# 其他情况14:50强制尝试，周期退出优先，未闭合隔夜。

from dataclasses import dataclass
from Stragety.MiniQMT_Stragety.core.intraday_cost import session


@dataclass(frozen=True)
class Policy:
    stop: bool = False
    timed: bool = False
    trend: bool = False

    def block(self, history, i):
        # History starts with 60 warm-up closes. Only yesterday and earlier are known.
        return self.trend and history.iloc[i+59] >= 1.2*history.iloc[i+39]

    def force(self, minute, change):
        return minute >= (219 if self.timed else 229) or (self.stop and change>=.01)

    def target(self, minute):
        return .005 if self.timed and minute>=179 else .015


RULES = {
    'stop': (.04,200,Policy(stop=True)),
    'timed': (.04,200,Policy(timed=True)),
    'trend': (.04,200,Policy(trend=True)),
    'all': (.04,200,Policy(True,True,True)),
}
