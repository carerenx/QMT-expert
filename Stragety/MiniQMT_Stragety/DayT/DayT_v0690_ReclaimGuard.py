# 离线检查 python -m backtest.fiber_reclaim_guard，无实盘入口。详见 DayT_v0690_ReclaimGuard.md。
# 原周期 80 日涨 80% 后回撤 17.5% 退出，突破旧峰或深跌 47.5% 且达 MA6 恢复。
# 退出后再跌 10% 且 60 日内收复退出信号收盘时提前恢复，原周期独立运行。
# 主检再次跌破则撤回且不重试。对照在首次收复检查量超前 20 日均量、20 日涨幅超上证。
# 另测连续两日收复，或首次收复再跌破后第二次收复，均在 60 日内且保留失败退出。


def guarded(state, closes, eligible, protect, confirmation='first'):
    plan = state.copy()
    events = []
    for i, price in enumerate(closes):
        if state[i]:
            continue
        if i == 0 or state[i-1]:
            start = i
            level = price
            ready = False
            tried = False
            active = False
            crossed = False
            retest = False
        if price <= level * .9:
            ready = True
        if crossed and price < level:
            retest = True
        if ready and not tried and price >= level and i-start <= 60:
            crossed = True
            if confirmation == 'two' and closes[i-1] < level:
                continue
            if confirmation == 'retest' and not retest:
                continue
            tried = True
            active = bool(eligible[i])
            if active:
                events.append(dict(entry=i, failure=None))
        if active and protect and price < level:
            events[-1]['failure'] = i
            active = False
        if active:
            plan[i] = 2
    return plan, events
