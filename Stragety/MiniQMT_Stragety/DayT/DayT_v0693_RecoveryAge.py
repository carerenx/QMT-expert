# 离线检查 python -m backtest.fiber_recovery_age，无实盘入口。详见 DayT_v0693_RecoveryAge.md。
# 80 日涨 80% 后跟踪峰值，回撤 17.5% 退出，突破旧峰或深跌 47.5% 且站上或等于 MA6 恢复。
# 从清仓后首笔恢复成交算起，满 60 日仍未跟踪且昨收低于调整后首买价，减至最多 200 股，
# 启动跟踪后解除。对照 20、120 日和仅指定恢复原因触发。每日 09:35 决策，次分钟撮合。
# 追加对照在收复调整买回价时提前解限，同周期只触发一次。


class RecoveryAge:
    def __init__(self, wait, reason=None, release=False):
        self.wait = wait
        self.reason = reason
        self.release = release
        self.current = None
        self.cycles = []
        self.limited = False

    def close(self, close, prior_peak, was_full, invested, peak):
        self.price = close
        self.armed = peak > 0
        self.invested = invested
        self.entry = not was_full and invested
        if self.entry:
            self.kind = 'breakout' if close > prior_peak else 'deep'
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        self.day = i
        if not self.invested:
            self.limited = False
            self.current = None
            return planned
        if self.entry and shares[0] == 0:
            self.current = dict(reason=self.kind, signal=i, fill=None, arm=None, trigger=None)
            self.cycles.append(self.current)
        cycle = self.current
        if cycle is None:
            return planned
        if self.armed:
            if cycle['arm'] is None:
                cycle['arm'] = i
            self.limited = False
        elif cycle['fill'] is not None and i-cycle['fill'] >= self.wait:
            if self.price < cycle['price'] and cycle['trigger'] is None:
                cycle['trigger'] = i
                self.limited = True
            elif self.release and self.price >= cycle['price']:
                self.limited = False
        if self.limited and self.reason in ('both', cycle['reason']):
            planned[0] = min(planned[0], 200-shares[0])
        return planned

    def buy(self, price):
        if self.current is not None and self.current['fill'] is None:
            self.current['fill'] = self.day
            self.current['price'] = price
