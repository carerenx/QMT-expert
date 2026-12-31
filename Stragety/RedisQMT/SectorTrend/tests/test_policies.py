"""Offline causal signals, weekday routing and panic confirmation."""
import ast
from pathlib import Path

import pandas as pd

from Stragety.RedisQMT.SectorTrend import SectorTrend_v1_WeeklyLeadership as trend
from Stragety.RedisQMT.SectorTrend import SectorRebound_v2_PanicRepair as rebound


def test_policies_are_independent_and_use_the_declared_same_pool():
    assert trend.CODES==rebound.CODES and len(set(trend.CODES))==10
    for policy in (trend,rebound):
        tree=ast.parse(Path(policy.__file__).read_text(encoding='utf-8'))
        assert not any(isinstance(node,ast.ImportFrom) for node in ast.walk(tree))


def test_weekly_leadership_only_enters_monday_with_price_confirmation():
    signal=dict(leader=True,ma20=10.)
    monday=pd.Series(dict(close=10.1,tradable=True),name='20261116100000')
    tuesday=monday.rename('20261117100000')
    assert trend.secondary_entry(signal,monday,10.,'100000',True)
    assert not trend.secondary_entry(signal,tuesday,10.,'100000',True)
    assert not trend.secondary_entry(signal,monday,10.2,'100000',True)


def test_panic_qualification_uses_only_supplied_completed_daily_rows():
    close=[100.+i*.1 for i in range(77)]+[103.,99.,95.]
    daily={code:pd.DataFrame(dict(close=close,amount=1e8)) for code in rebound.CODES}
    signal=rebound.secondary_signals(daily,False)[rebound.CODES[0]]
    assert signal['leader'] and signal['good']
    assert signal['prior_close']==95.
    assert signal['score']<-.06
    assert rebound.secondary_entry(signal,pd.Series(dict(close=95.1)),95.,'100000',True)
    assert not rebound.secondary_entry(signal,pd.Series(dict(close=94.9)),94.,'100000',True)
    assert not rebound.secondary_entry(signal,pd.Series(dict(close=95.1,tradable=False)),95.,'100000',True)


def test_panic_stop_profit_and_expiry_are_distinct():
    position=dict(buy_notional=1000.,bought=100,quantity=100,buy_fee=5.,sell_notional=0.,sell_fee=0.)
    signal=dict(recovery_ma5=11.)
    assert rebound.secondary_exit(position,signal,dict(close=9.3,low=9.2),'100000',1)=='hard-stop'
    assert rebound.secondary_exit(position,signal,dict(close=10.4,low=10.3),'100000',1)=='repair-profit'
    assert rebound.secondary_exit(position,signal,dict(close=10.,low=9.9),'145000',1200)=='repair-expiry'
