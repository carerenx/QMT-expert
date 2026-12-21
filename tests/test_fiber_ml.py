import numpy as np
import pandas as pd

from Stragety.MiniQMT_Stragety.DayT import DayT_v0663_MLReverse as model


def test_labels_in_current_future_and_held_out_data_are_not_used():
    rng = np.random.default_rng(663)
    days = pd.date_range('2025-01-01',periods=8,freq='MS').strftime('%Y%m%d').repeat(100)
    frame = pd.DataFrame(rng.normal(size=(800,len(model.FEATURES))),columns=model.FEATURES)
    frame['day'] = days
    frame['gross'] = frame.r1*.01
    frame['jump'] = (frame.r1>0).astype(float)
    frame['cost'] = .002
    frame['pool'] = True
    frame.loc[0:19,'pool'] = False
    result = model.train_predict(frame)
    assert result.edge[:600].isna().all()
    assert result.edge[600:].notna().all()
    frame.loc[(~frame.pool)|(frame.day>='20250701'),['gross','jump']] = 999.
    check = model.train_predict(frame)
    np.testing.assert_allclose(result.loc[600:699,['edge','risk']],check.loc[600:699,['edge','risk']])


def test_candidate_is_causal():
    price = np.full((1,240),40.)
    price[0,10] = 41.
    bars = dict(mark=price,volume=np.ones_like(price)*500,open=np.full_like(price,40.),
                previous=[40.],history=pd.Series([40.]*60))
    market = np.zeros_like(price)
    original = next(model.candidates(bars,market))
    assert original[:2]==(0,10)
    price[0,11:] = 100.
    bars['volume'][0,11:] = 1.
    market[0,11:] = .09
    assert next(model.candidates(bars,market))==original


def test_no_sale_without_shares_or_signal():
    assert model.session({'signal':[20]},0,10000,0,100)==[]
    assert model.session({'signal':[-1]},0,10000,0,200)==[]
