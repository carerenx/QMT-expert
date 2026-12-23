# 离线检查 python -m backtest.fiber_reclaim，无实盘入口。详见 DayT_v0689_Reclaim.md。
# 沿用 80 日上涨 80% 后回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达到 MA6 恢复。
# 空仓信号期间相对退出信号收盘再跌至少 10% 后收复该价也恢复，并清除峰值。
# 对照组保持原周期独立运行，收复后持有至原周期接管，另测限前 60 个交易日触发。


def overlay(state, closes, limit=None):
    plan = state.copy()
    for i, price in enumerate(closes):
        if state[i]:
            continue
        if i == 0 or state[i-1]:
            start = i
            level = price
            ready = False
            active = False
        if price <= level * .9:
            ready = True
        if ready and price >= level and (limit is None or i-start <= limit):
            active = True
        if active:
            plan[i] = 2
    return plan


class Reclaim:
    def __init__(self, drop):
        self.drop = drop
        self.level = None
        self.ready = False
        self.entries = 0

    def close(self, close, prior_peak, was_full, invested, peak):
        if was_full and not invested:
            self.level = close
            self.ready = False
        elif not was_full and not invested:
            if close <= self.level * (1 - self.drop):
                self.ready = True
            if self.ready and close >= self.level:
                self.entries += 1
                return True, 0.
        return invested, peak

    def buy(self, price):
        pass
