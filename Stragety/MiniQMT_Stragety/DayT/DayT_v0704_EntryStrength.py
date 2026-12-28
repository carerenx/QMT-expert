# 离线检查 python -m pytest -q tests/test_fiber_entry_strength.py
# 离线运行 python -m backtest.fiber_entry_strength，无实盘入口。详见 DayT_v0704_EntryStrength.md。
# 80 日涨 80% 跟踪峰值，回撤 17.5% 退出，破旧峰或深跌 47.5% 达 MA6 恢复。
# 昨收高于上行 MA20，或 09:35 高于参考昨收且前五分钟量达过去 20 日同期中位数 1.5 倍，
# 恢复时按可用现金买足。否则半仓后回落 8% 内能多买一手才分批等 20 日。次分钟模拟成交。
import numpy as np


def strength(closes, volume, previous, quote):
    ma = np.mean(closes[-20:])
    trend = closes[-1] > ma > np.mean(closes[-25:-5])
    typical = np.median(volume[:-1])
    ratio = volume[-1] / typical if typical > 0 else 0.
    return bool(trend), ratio, quote > previous


class EntryStrength:
    def __init__(self, gap, history, volume, previous, mode='either'):
        self.gap = gap
        self.history = history
        self.volume = volume
        self.previous = previous
        self.mode = mode
        self.decisions = []

    def close(self, close, prior_peak, was_full, invested, peak):
        return self.gap.close(close, prior_peak, was_full, invested, peak)

    def orders(self, i, planned, shares, cash, quote):
        size = planned[0]
        planned = self.gap.orders(i, planned, shares, cash, quote)
        if self.gap.pending and size >= 200 and self.gap.candidate:
            # Index 59+i is the last completed close. No current bar after 09:35.
            if i < 20:
                raise ValueError('insufficient opening volume history')
            trend, ratio, up = strength(self.history[i+35:i+60], self.volume[i-20:i+1],
                                        self.previous[i], quote)
            surge = up and ratio >= 1.5
            direct = {'either': trend or surge, 'trend': trend, 'surge': surge,
                      'both': trend and surge, 'reverse': not (trend or surge),
                      'low': trend or (up and ratio >= 1.2),
                      'high': trend or (up and ratio >= 2.)}[self.mode]
            self.decision = dict(day=i, trend=trend, ratio=ratio, up=up, direct=direct)
            if direct:
                self.gap.candidate = False
                planned[0] = size
        else:
            self.decision = None
        return planned

    def buy(self, price):
        if self.decision is not None:
            self.decisions.append(self.decision)
        self.gap.buy(price)
