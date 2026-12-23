# 离线检查 python -m backtest.fiber_recovery_steps，无实盘入口。详见 DayT_v0694_RecoverySteps.md。
# 80 日涨 80% 后回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达 MA6 恢复。
# 清仓后首买满 60 日未启动跟踪且昨收低于调整买价，限 200 股。从下一日开始，
# 股或上证收盘站上走高的 MA20（比五日前高）放至 300 股，同日都达标或启动跟踪解限。
# 对照只看个股、只看上证、两者同时确认，均一次解限。09:35 决策，次分钟撮合。


def rising(series):
    mean = series.rolling(20).mean()
    return ((series > mean) & (mean > mean.shift(5))).to_numpy()[59:]


class RecoverySteps:
    def __init__(self, mode, stock, market):
        self.mode = mode
        self.stock = stock
        self.market = market
        self.pending = False
        self.fill = None
        self.triggered = False
        self.limit = None
        self.triggers = 0
        self.partial = 0
        self.released = 0
        self.limits = {}

    def close(self, close, prior_peak, was_full, invested, peak):
        self.price = close
        self.entry = not was_full and invested
        if not invested or peak > 0:
            self.pending = False
            self.fill = None
            self.limit = None
        return invested, peak

    def orders(self, i, planned, shares, cash, quote):
        self.day = i
        if self.entry and shares[0] == 0:
            self.pending = True
            self.triggered = False
        if self.fill is None:
            return planned
        if not self.triggered and i-self.fill >= 60 and self.price < self.buy_price:
            self.limit = 200
            self.triggered = True
            self.triggers += 1
        elif self.limit is not None and self.mode != 'age60':
            stock = self.stock[i]
            market = self.market[i]
            if self.mode == 'stock':
                release = stock
            elif self.mode == 'market':
                release = market
            else:
                release = stock and market
            if release:
                self.limit = None
                self.released += 1
            elif self.mode == 'steps' and self.limit == 200 and (stock or market):
                self.limit = 300
                self.partial += 1
        if self.limit is not None:
            planned[0] = min(planned[0], self.limit-shares[0])
            self.limits[i] = self.limit
        return planned

    def buy(self, price):
        if self.pending:
            self.fill = self.day
            self.buy_price = price
            self.pending = False
