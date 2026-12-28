import numpy as np
import pandas as pd

from backtest.fiber_peak_attribution import PARTS, decompose, ledger


def test_dividend_precedes_fill_and_sale_stops_exposure():
    cols = ['day','quantity','price','fee']
    base = pd.DataFrame([[3,-200,12,6]], columns=cols)
    half = pd.DataFrame([[1,-100,10,5],[2,100,11,5],[3,-200,12,6]], columns=cols)
    f = ledger([1,2,3,4], [10,12,13,15], [0,.2,.5,0], base, half)
    np.testing.assert_allclose(f.gap, [-5,-130,-130,-130])
    after = decompose(f, 1, 100)
    np.testing.assert_allclose(after[PARTS].sum(), [-570,0,450,0,-5])


def test_raw_missing_differs_from_matched_holding():
    cols = ['day','quantity','price','fee']
    base = pd.DataFrame([[1,100,10,5],[2,-300,11,7]], columns=cols)
    half = pd.DataFrame([[1,-100,10,5],[2,-100,11,5]], columns=cols)
    f = ledger([1,2,3], [10,12,13], [0,0,0], base, half)
    np.testing.assert_allclose(f.gap, [0,-198,-198])
    after = decompose(f, 1, 100)
    np.testing.assert_allclose(after[PARTS].sum(), [-300,-300,0,400,2])
