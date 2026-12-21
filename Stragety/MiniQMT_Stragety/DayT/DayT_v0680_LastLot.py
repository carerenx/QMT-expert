# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_v0628_qmt_replay.py -q
# 离线回放 python -m backtest.fiber_lastlot，无实盘入口，详见 DayT_v0680_LastLot.md
# 沿用 v0628 的反T信号、首卖60%和后续卖出计划，仅在反T新卖出时
# 额外保留一手可配对库存。正T、买回和主动建仓开关不变。


def protected_size(planned, available, lot):
    capacity = max(0, int(available)//lot-1)*lot
    return min(planned,capacity)
