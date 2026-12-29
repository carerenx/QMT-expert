import numpy as np
import pandas as pd

from backtest.fiber_exposure_gap import PARTS, exit_effects, ledger


def fills(*rows):
    return pd.DataFrame(rows, columns=['day','quantity','price','fee'])


def test_interaction_is_shared_between_exits():
    # Standalone gains 10 and -5, plus a joint gain of 12.
    np.testing.assert_allclose(exit_effects([100,110,95,117]), [16,1])


def test_exit_and_reentry_split_at_execution_and_count_dividend():
    active = fills((1,-200,9.99,6), (3,300,7.01,5))
    f = ledger([1,2,3], np.array([9.,8.,9.]), np.array([10.,8.,7.]),
               np.array([0.,.1,0.]), active, fills())
    np.testing.assert_allclose(f.flat, [200,180,200])
    np.testing.assert_allclose(f.more, [0,0,200])
    np.testing.assert_allclose(f.slippage, [-2,0,-3])
    np.testing.assert_allclose(f[PARTS].sum(axis=1), [192,180,392])
    assert f.episode.tolist() == [1,1,1]


def test_partial_exit_then_open_ended_flat_period():
    active = fills((1,-100,10,5), (2,-100,11,5))
    passive = fills((1,100,10,5))
    f = ledger([1,2], np.array([11.,12.]), np.array([10.,11.]), np.zeros(2), active, passive)
    np.testing.assert_allclose(f.less, [-200,0])
    np.testing.assert_allclose(f.flat, [0,-300])
    np.testing.assert_allclose(f.fees, [0,-5])
    assert f.episode.tolist() == [0,1]
