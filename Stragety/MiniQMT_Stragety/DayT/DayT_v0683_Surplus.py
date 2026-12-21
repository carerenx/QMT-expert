# -*- coding: utf-8 -*-
# 检查 python -m pytest tests/test_v0628_qmt_replay.py -q
# 离线回放 python -m backtest.fiber_lastlot surplus，详见 DayT_v0683_Surplus.md，无实盘入口
# 反T留一手、卖前留10%上涨差价和双边费，跨日缺仓09:35尝试补回200股。
# 正T隔夜超出200股暂停做T，次日或昨收跌破MA20后09:35按报价下浮0.3%卖出超额部分。
# 未成交逐日重新判断，恢复200股后次日恢复原做T。


def exit_quantity(mode, shares, completed):
    if shares<=200:
        return 0
    if mode=='ma20' and completed.iloc[-1]>=completed.iloc[-20:].mean():
        return 0
    return (shares-200)//100*100
