"""Independent, causal v2/v3 mechanisms; no bridge access."""
import ast
from pathlib import Path

import pandas as pd
import pytest

from Stragety.RedisQMT.ReboundReversal import ReboundReversal_v2_StrongPullback as v2
from Stragety.RedisQMT.ReboundReversal import ReboundReversal_v3_PanicReclaim as v3


@pytest.mark.parametrize('policy',[v2,v3])
def test_no_future_data_or_historical_strategy_import(policy):
    dates=pd.bdate_range('20250101',periods=180).strftime('%Y%m%d')
    close=pd.Series(range(100,280),index=dates,dtype=float)
    frame=pd.DataFrame(dict(open=close,high=close+1,low=close-1,close=close,volume=1000.,amount=2e8))
    before=policy.indicators(frame.iloc[:160])
    frame.loc[dates[160]:,['close','high','low']]*=2
    pd.testing.assert_frame_equal(before,policy.indicators(frame).iloc[:160])
    tree=ast.parse(Path(policy.__file__).read_text(encoding='utf-8'))
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom):
            assert not any('ReboundReversal_v' in alias.name for alias in node.names)


def test_strong_pullback_detects_recovery_after_short_oversold_move():
    dates=pd.bdate_range('20250101',periods=161).strftime('%Y%m%d')
    values=[float(100+i) for i in range(155)]+[250.,246.,243.,241.,240.,242.]
    close=pd.Series(values,index=dates)
    frame=pd.DataFrame(dict(open=close,high=close+.5,low=close-.5,close=close,volume=1000.,amount=2e8))
    assert bool(v2.indicators(frame).rebound.iloc[-1])
    frame.loc[dates[-1],'close']=239.
    assert not bool(v2.indicators(frame).rebound.iloc[-1])


def test_panic_reclaim_requires_both_prior_decline_and_recovery():
    dates=pd.bdate_range('20250101',periods=30).strftime('%Y%m%d')
    close=pd.Series([10.]*24+[9.7,9.4,9.1,8.8,8.6,9.2],index=dates)
    frame=pd.DataFrame(dict(open=close-.1,high=close+.1,low=close-.2,close=close,volume=1000.,amount=2e8))
    frame.loc[dates[-1],'high']=9.25
    assert bool(v3.indicators(frame).rebound.iloc[-1])
    frame.loc[dates[-1],'close']=8.5
    assert not bool(v3.indicators(frame).rebound.iloc[-1])


def test_strong_pullback_minute_confirmation_is_a_vwap_reclaim():
    frame=pd.DataFrame(dict(open=[10.]*16,high=[10.01]*16,low=[9.99]*16,
        close=[10.]*16,volume=[100.]*16,amount=[100000.]*16))
    frame.loc[15,['high','close','volume','amount']]=[10.04,10.04,150.,150600.]
    assert v2.minute_trigger(frame)
    frame.loc[12:14,'low']=10.02
    assert not v2.minute_trigger(frame)
