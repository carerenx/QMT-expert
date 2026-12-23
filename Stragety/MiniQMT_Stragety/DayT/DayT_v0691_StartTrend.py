# 离线检查 python -m backtest.fiber_start_trend，无实盘入口。详见 DayT_v0691_StartTrend.md。
# 开户前一日调整收盘与 MA20 均严格高于 MA60，允许现金扩仓，否则限 200 股，整窗不切换。
# 周期涨幅 80 日内达 80% 后跟踪峰值，回撤 17.5% 退出，突破旧峰或深跌 47.5% 且到 MA6 恢复。


def strong_start(history, first_day):
    past = history.loc[history.index < first_day].tail(60)
    if len(past) != 60 or not past.notna().all():
        raise ValueError('60 completed sessions required')
    slow = past.mean()
    return bool(past.iloc[-1] > slow and past.iloc[-20:].mean() > slow)
