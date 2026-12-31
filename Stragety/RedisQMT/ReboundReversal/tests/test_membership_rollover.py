"""A constituent added today still needs prior history before selection."""
import pandas as pd

from Stragety.RedisQMT.ReboundReversal import ReboundReversal_v1_Confirmation as policy
from Stragety.RedisQMT.ReboundReversal.core import runtime


def test_today_new_constituent_is_included_in_history_requests(monkeypatch):
    dates=list(pd.bdate_range(end='20261012',periods=300).strftime('%Y%m%d'))
    old={f'{600000+i:06d}.SH' for i in range(500)}
    new=(old-{'600000.SH'})|{'600999.SH'}
    monkeypatch.setattr(runtime,'ensure',lambda *args,**kwargs:None)
    monkeypatch.setattr(runtime,'load_universe',lambda *args,**kwargs:({d:old for d in dates[-8:-1]},new))
    frame=pd.DataFrame(dict(open=10.,high=10.1,low=9.9,close=10.,volume=1000.,amount=2e8),index=dates[:-1])
    template=policy.indicators(frame)
    monkeypatch.setattr(policy,'indicators',lambda frame:template.copy())
    class Data:
        def get_trading_dates(self,*args,**kwargs):
            return dates
        def get_market_data_ex(self,fields,codes,**kwargs):
            assert '600999.SH' in codes
            return {code:frame.copy() for code in codes}
    histories,_,_=runtime.prepare(Data(),policy,None,dates[-1])
    assert '600999.SH' in histories
