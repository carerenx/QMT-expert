import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT import DayT_v0662_WalkForward as model


def test_monthly_no_leak_and_minimum_count():
    days = pd.bdate_range('20250102',periods=210).strftime('%Y%m%d')
    first = next(i for i in range(140,len(days)) if days[i][:6]!=days[i-1][:6])
    returns = np.full((len(days),8),np.nan)
    returns[first-19:first,0] = .01
    assert model.select(days,returns)[first]==-1
    returns[first-20,0] = .01
    returns[first:,1] = .20
    choice = model.select(days,returns)
    assert choice[first]==choice[first+1]==0
    assert choice[-1]==1


def test_rolling_threshold_and_first_hit():
    price = np.full((22,240),40.)
    price[19:,10:14] = 40.4
    starts = model.triggers(dict(mark=price))
    assert starts[19,0]==-1
    assert starts[20,0]==10
    price[21] *= 2
    assert model.triggers(dict(mark=price))[20,0]==10


def test_exit_clock_retry_and_cash():
    price = np.full((1,240),40.)
    b = dict(mark=price,open=price,volume=price*10,previous=[40.])
    assert not model.execute(b,0,20,-1,50,0)
    assert not model.execute(b,0,20,1,2000,0)
    assert [t[0] for t in model.execute(b,0,20,-1,1000,0)]==[21,36]
    b['volume'][0,36] = 0
    assert model.execute(b,0,20,-1,1000,0)[1][0]==38
    b['volume'][0,36:] = 0
    assert len(model.execute(b,0,20,-1,1000,0))==1


def test_no_inventory_or_no_selection():
    assert not model.session(dict(choices=[-1]),0,5000,0,100)
    assert not model.session(dict(choices=[1]),0,5000,0,0)
