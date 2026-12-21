import numpy as np
import pandas as pd
from backtest.fiber_starts import LENGTH, starts, window


def test_first_complete_month_after_warmup():
    days = pd.bdate_range('2020-04-03',periods=600).strftime('%Y%m%d')
    indices = starts(days)
    assert indices[0]>=20 and indices[-1]+LENGTH<=len(days)
    assert all(days[i][:6]!=days[i-1][:6] for i in indices)


def test_reset_does_not_credit_start_dividend_or_reuse_old_cash():
    n = LENGTH+20
    prices = np.full((n,240),10.)
    div = np.zeros(n)
    div[19:22] = [2.,1.,.1]
    b = dict(days=pd.bdate_range('2020-04-03',periods=n).strftime('%Y%m%d'),
             history=pd.Series([10.]*(n+59)),mark=prices,close=prices,open=prices,
             volume=prices*100,previous=np.full(n,10.),div=div)
    results = list(window(b,20))
    assert len(results)==2 and b['div'][20]==1.
    for row in results:
        assert np.isclose(row['hold'],20/4141.58)
        assert np.isclose(row['limited'],row['hold'])
        assert row['limited_fills']==0 and row['base_fills']==1
