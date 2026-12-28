# 离线检查 python -m pytest -q tests/test_fiber_lot_gap.py
# 离线回测 python -m backtest.fiber_lot_gap，无实盘入口。详见 DayT_v0700_LotGap.md。
# 80 日涨 80% 跟踪峰值，回落 17.5% 退出，突破旧峰或深跌 47.5% 且达 MA6 恢复。
# 空仓买回时若先买半数整手后余款在 8% 回落内有望多买一手，等够目标或满 20 日。
# 每日 09:35 按限价和费用估算，次分钟撮合。原周期退出优先。
import numpy as np


def required_drop(cash, quote, size):
    first = (size // 100 + 1) // 2 * 100
    limit = np.round(quote * 1.003, 2)
    value = first * limit
    remaining = cash - value - max(5., value * .00025) - value * .00001
    affordable = np.floor((remaining - 5.) / ((size + 100 - first) * 1.00026) * 100) / 100
    return first, 1 - affordable / limit


class LotGap:
    def __init__(self, threshold=.08, wait=20):
        self.threshold = threshold
        self.wait = wait
        self.pending = False
        self.active = None
        self.events = []
        self.minimum = float('inf')

    def close(self, close, prior_peak, was_full, invested, peak):
        self.entry = invested and not was_full
        self.invested = invested
        return invested, peak

    def buy(self, price):
        if self.pending:
            self.pending = False
            if self.candidate:
                self.active = dict(day=self.day, target=self.target, cap=self.cap,
                                   drop=self.drop, reason='open', reached=False)
                self.events.append(self.active)

    def orders(self, i, planned, shares, cash, quote):
        self.day = i
        if not self.invested:
            self.pending = False
        if self.entry and shares[0] == 0:
            self.pending = True
        if self.pending and planned[0] > 0:
            size = int(planned[0])
            self.candidate = False
            if size >= 200:
                self.cap, self.drop = required_drop(cash[0], quote, size)
                self.minimum = min(self.minimum, self.drop)
                if self.drop <= self.threshold:
                    self.candidate = True
                    self.target = size + 100
                    planned[0] = self.cap
        event = self.active
        if event is None:
            return planned
        if shares[0] >= event['target']:
            event['reached'] = True
        if not self.invested:
            event['reason'] = 'exit'
        elif event['reached']:
            event['reason'] = 'filled'
        elif i - event['day'] >= self.wait:
            event['reason'] = 'timeout'
        elif shares[0] + planned[0] < event['target']:
            planned[0] = min(planned[0], max(0, event['cap'] - shares[0]))
        if event['reason'] != 'open':
            self.active = None
        return planned
