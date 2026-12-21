# -*- coding: utf-8 -*-
# 离线检查 python -m pytest tests/test_fiber_buffer.py -q
# 离线回测 python -m backtest.fiber_buffer develop 后 python -m backtest.fiber_buffer validate
# 无实盘入口，详见 DayT_v0666_LotBuffer.md。80日低点上涨80%后自峰回撤17.5%退出，
# 回撤47.5%后站上MA6或突破原峰再入。09:35扣一手报价的1%、3%、5%再算可买手数，卖出不变。
def available(cash, quote, *, fraction):
    return cash - 100 * quote * fraction
