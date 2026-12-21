import pandas as pd
import pytest

from backtest.fiber_regime import regime


def test_weak_market_is_separate_from_stock_trend():
    stock = pd.Series([100.]*64)
    index = pd.Series([100.]*60+[94.,95.,98.,102.])
    assert list(regime.targets(stock,index,'market'))[-4:] == [-1,-1,-1,2]
    for rule in ('stock','both'):
        assert set(regime.targets(stock,index,rule)) == {2}


def test_both_weak_and_no_lookahead():
    prices = pd.Series([100.]*60+[90.,91.,92.,104.])
    path = list(regime.targets(prices,prices,'both'))
    assert path[-4:] == [-1,-1,-1,2]
    assert path[:-1] == list(regime.targets(prices[:-1],prices[:-1],'both'))


def test_cycle_exit_overrides_market_reduction():
    prices = pd.Series([100.]*79+[200.,164.,201.,204.])
    index = pd.Series([100.]*79+[90.,90.,90.,103.])
    assert list(regime.targets(prices,index,'market'))[-4:] == [-1,0,1,2]


def test_refuse_shifted_market_dates():
    prices = pd.Series([100.]*80)
    with pytest.raises(ValueError):
        list(regime.targets(prices,prices.iloc[1:],'both'))
