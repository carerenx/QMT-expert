"""Synthetic minute replay verifies causal execution and net equity accounting."""
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from Stragety.RedisQMT.ReboundReversal.research import replay


@pytest.mark.parametrize('with_auction',[False,True])
def test_replay_uses_next_minute_accounts_for_fees_and_does_not_sell_t0(tmp_path, monkeypatch, with_auction):
    monkeypatch.setattr(replay, 'OUT', tmp_path)
    day='20260804'
    code='600000.SH'
    index=[day+value for value in replay.TIMES]
    bars=pd.DataFrame(dict(open=10.,high=10.01,low=9.99,close=10.,volume=100.,amount=100000.),index=index)
    bars.loc[day+'094600',['high','close','volume','amount']]=[10.04,10.04,200.,200800.]
    bars.loc[day+'094700',['open','high','low','close','amount']]=[10.04,10.07,10.03,10.04,100400.]
    # Trigger the stop after entry, but all newly acquired shares are T+1 locked.
    bars.loc[day+'100000':,['open','high','low','close','amount']]=[9.8,9.81,9.79,9.8,98000.]
    folder=tmp_path/'minutes'
    folder.mkdir()
    bars.to_pickle(folder/f'{code}_{day}.pkl')
    daily=pd.DataFrame([dict(open=10.,high=bars.high.max(),low=bars.low.min(),close=9.8,
        volume=bars.volume.sum(),amount=bars.amount.sum())],index=[day])
    if with_auction:
        auction=tmp_path/'auction'
        auction.mkdir()
        pd.DataFrame(dict(open=[10.],high=[10.],low=[10.],close=[10.],volume=[50.],amount=[50000.]),
                     index=[day+'093000']).to_pickle(auction/f'{code}_{day}.pkl')
        daily['volume']+=50
        daily['amount']+=50000
    previous=pd.DataFrame([dict(open=10.,high=10.1,low=9.9,close=10.,volume=10000.,amount=2e8,
        atr=.2,ma20=10.,structure_low=9.9,reversal=True,ret10=.1)],index=['20260803'])
    archive=SimpleNamespace(frames={(code,'none'):pd.concat([previous,daily]),
        ('000905.SH','none'):pd.DataFrame(dict(open=10.,high=10.,low=10.,close=10.,volume=100.,amount=100000.),index=['20260803',day])},
        features={code:previous},sessions=[day])
    plans={day:dict(candidates={code:'trend'},dates=['20260803',day],enabled=True)}
    replay.replay(archive,plans,10000.,.001,None)
    summary=json.loads((tmp_path/'summary_10000_0.001.json').read_text())
    orders=json.loads((tmp_path/'orders_10000_0.001.json').read_text())
    assert summary['fills']==1 and summary['closed_trades']==0
    assert orders[0]['execution_stamp']==day+'094700'
    assert orders[0]['filled']==200
    assert all(order['side']=='BUY' for order in orders)
    assert summary['fees']==5.
    assert summary['ending_equity']==pytest.approx(10000-200*orders[0]['price']-5+200*9.8)


def test_incomplete_cached_minute_session_is_rejected(tmp_path,monkeypatch):
    monkeypatch.setattr(replay,'OUT',tmp_path)
    folder=tmp_path/'minutes'
    folder.mkdir()
    pd.DataFrame(dict(open=[1.],high=[1.],low=[1.],close=[1.],volume=[1.],amount=[100.]),
                 index=['20260804093100']).to_pickle(folder/'600000.SH_20260804.pkl')
    with pytest.raises(ValueError,match='Incomplete'):
        replay.minutes('600000.SH','20260804')
