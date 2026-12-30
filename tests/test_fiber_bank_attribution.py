import numpy as np
import pandas as pd

from backtest.fiber_bank_attribution import pnl


def test_partial_sale_and_dividend_before_trade():
    trades = pd.DataFrame([[1,200,10,5],[2,-100,12,6]], columns=['day','quantity','price','fee'])
    daily = pnl([1,2,3], np.array([11,13,10]), np.array([.1,.2,0]), trades, 0)
    np.testing.assert_allclose(daily, [195,334,-300])


def test_initial_inventory_and_no_trades():
    empty = pd.DataFrame(columns=['day','quantity','price','fee'])
    daily = pnl([1,2], np.array([10,11]), np.array([0,.2]), empty, 200)
    np.testing.assert_allclose(daily, [0,240])
    np.testing.assert_allclose(pnl([1,2], np.array([10,11]), np.array([0,.2]), empty, 0), 0)
