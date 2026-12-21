import numpy as np
import pandas as pd

from backtest.fiber_attribution import CASH, periods, shapley


def test_flat_excludes_sale_day_dividend_but_includes_missed_reentry_dividend():
    b = dict(days=['01','02','03','04'],open=np.full((4,1),10.),close=np.full((4,1),12.),
             div=np.array([0.,.5,.2,.1]))
    sale = CASH+100+2200-6
    buy = sale-1800-5
    trades = pd.DataFrame([['02',-200,11.,6.,sale,0],['03',200,9.,5.,buy,200]],
                          columns=['day','quantity','price','fee','cash','shares'])
    book = periods(b,trades)
    assert np.isclose(book.flat.sum(),360.)
    assert np.isclose(book.pnl.sum(),buy+20+2400-CASH-2000)
    assert np.isclose(book.pnl.sum()-book.hold.sum(),360.-11.)
    assert np.isclose(book.equity.iat[-1],buy+20+2400)


def test_shapley_splits_interaction_symmetrically_and_keeps_negative_effect():
    assert shapley({0:100.,1:80.,2:110.,3:100.},2)==[-15.,15.]
