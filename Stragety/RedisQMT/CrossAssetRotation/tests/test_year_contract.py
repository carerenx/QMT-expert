"""Known halts are valuation-only, never entry/exit or invented trades."""
import pandas as pd
import pytest

from Stragety.RedisQMT.CrossAssetRotation.research.tactical_year import valuation_frame
from Stragety.RedisQMT.CrossAssetRotation.core.halts import regular_labels
from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v2_MacroRepair as policy
from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v3_IndexAgnostic as agnostic


def test_known_morning_halt_uses_only_previous_close_before_resumption():
    code='513100.SH'
    day='20260409'
    actual=pd.DataFrame(dict(open=10.,high=10.1,low=9.9,close=10.,volume=100.,amount=100000.),index=regular_labels(code,day))
    marked=valuation_frame(actual,code,day,9.8)
    assert len(actual)==180 and len(marked)==240
    assert marked.loc[day+'093100','close']==9.8
    assert not marked.loc[day+'093100','tradable']
    assert marked.loc[day+'093100','volume']==0
    assert marked.loc[day+'103100','tradable']
    signal=dict(leader=True,is_reversion=False,index_down=True,ma20=9.)
    assert not policy.secondary_entry(signal,marked.iloc[0],9.,'093100',True)
    p=dict(buy_notional=1200.,bought=100)
    assert policy.secondary_exit(p,signal,marked.iloc[0],'093100',100)==''


def test_unknown_minute_gap_still_fails():
    labels=regular_labels('513500.SH','20260409')[1:]
    actual=pd.DataFrame(dict(open=10.,high=10.,low=10.,close=10.,volume=100.,amount=100000.),index=labels)
    with pytest.raises(ValueError,match='labels changed'):
        valuation_frame(actual,'513500.SH','20260409',9.8)


def test_agnostic_policy_accepts_qualified_commodity_even_when_index_is_strong():
    signal=dict(leader=True,is_reversion=False,index_down=False,ma20=9.)
    bar=pd.Series(dict(close=10.,tradable=True))
    assert not policy.secondary_entry(signal,bar,9.5,'093500',True)
    assert agnostic.secondary_entry(signal,bar,9.5,'093500',True)


def test_cross_day_exit_recovery_uses_each_sessions_own_prior_daily_data():
    from types import SimpleNamespace
    from Stragety.RedisQMT.CrossAssetRotation.research.tactical_year import CausalYearMarket
    seen=[]
    code='159981.SZ'
    def signals(daily,weak):
        return {code:dict(threshold=float(daily[code].close.iloc[-1]))}
    def exit_rule(position,signal,bar,time,age):
        seen.append((time,signal['threshold']))
        return ''
    market=object.__new__(CausalYearMarket)
    market.day='20260106'
    market.dates=['20260102','20260105','20260106']
    market.policy=SimpleNamespace(secondary_signals=signals,secondary_exit=exit_rule,REVERSION_RECOVERY_MA_DAYS=1)
    previous=pd.DataFrame(dict(close=[10.,10.,10.]),index=['20260105145800','20260105145900','20260105150000'])
    market.xtdata=SimpleNamespace(sessions=['20260105','20260106'],minutes={(code,'20260105'):previous},
        daily={code:pd.DataFrame(dict(close=[9.,11.]),index=['20260102','20260105'])})
    position=dict(entry_date='20260105',entry_stamp='20260105145800',last_exit_signal='20260105145800')
    current=pd.DataFrame(dict(close=[12.]),index=['20260106093100'])
    assert market.recover_secondary_exits(code,position,current)==''
    assert seen==[('145900',9.),('093100',11.)]


def test_commodity_trend_has_no_age_expiry_and_respects_stop_and_trail():
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v4_CommodityTrend as trend
    signal=dict(ma60=9.)
    position=dict(buy_notional=1000.,bought=100)
    assert trend.secondary_exit(position,signal,dict(close=10.5),'100000',24000)==''
    assert trend.secondary_exit(position,signal,dict(close=11.5),'100000',24001)==''
    assert trend.secondary_exit(position,signal,dict(close=10.8),'100000',24002)=='trend-trail'
    assert trend.secondary_exit(dict(buy_notional=1000.,bought=100),signal,dict(close=9.1),'100000',1)=='hard-stop'


def test_breakout_uses_prior_channel_and_has_no_profit_or_age_exit():
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v5_ChannelBreakout as breakout
    daily={code:pd.DataFrame(dict(close=range(100,180),high=range(101,181),low=range(99,179),amount=1e8))
           for code in breakout.CODES}
    signals=breakout.secondary_signals(daily,False)
    signal=signals[breakout.CODES[0]]
    assert signal['breakout']==180.
    assert signal['channel_low']==169.
    assert not breakout.secondary_entry(signal,dict(close=180.),0.,'100000',True)
    assert breakout.secondary_entry(signal,dict(close=180.1),0.,'100000',True)
    assert not breakout.secondary_entry(signal,dict(close=181.,tradable=False),0.,'100000',True)
    position=dict(buy_notional=18000.,bought=100)
    assert breakout.secondary_exit(position,signal,dict(close=200.),'140000',24000)==''
    assert breakout.secondary_exit(position,signal,dict(close=168.),'140000',24000)=='channel-break'


def test_account_brake_is_permanent_after_ten_percent_high_water_drawdown():
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v6_PortfolioBrake as brake
    state=dict(initial_cash=2500.)
    assert not brake.update_risk(state,3000.)
    assert not brake.update_risk(state,2700.01)
    assert brake.update_risk(state,2700.)
    assert brake.update_risk(state,3500.)


def test_account_brake_keeps_the_original_commodity_eligibility_rules():
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v4_CommodityTrend as trend
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v6_PortfolioBrake as brake
    daily={code:pd.DataFrame(dict(close=range(100,180),amount=1e8)) for code in trend.CODES}
    assert brake.secondary_signals(daily,False)==trend.secondary_signals(daily,False)


def test_calendar_risk_reset_preserves_real_cash_positions_and_exit_intent():
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v7_AnnualRiskBudget as annual
    position=dict(quantity=100,buy_notional=1000.,exit_reason='portfolio-drawdown')
    state=dict(initial_cash=9000.,cash=4700.,positions={'159980.SZ':position},risk_day='20251230')
    assert not annual.update_risk(state,10000.)
    state['risk_day']='20251231'
    assert annual.update_risk(state,9000.)
    state['risk_stop_signal']='20251231100000'
    assert annual.update_risk(state,9500.)
    state['risk_day']='20260105'
    assert not annual.update_risk(state,9200.)
    assert state['risk_peak']==9200. and state['risk_year']=='2026'
    assert state['cash']==4700. and state['positions']['159980.SZ']==position
    assert position['exit_reason']=='portfolio-drawdown'
    assert 'risk_stop_signal' not in state
    assert state['risk_cycles']==[dict(year='2025',peak=10000.,stopped=True,stop_signal='20251231100000')]
    assert not annual.update_risk(state,9200.)
    assert len(state['risk_cycles'])==1


@pytest.mark.parametrize('window,date',[('year','20270101'),('known','20260105')])
def test_start_diagnostic_rejects_unverified_or_mixed_windows(monkeypatch,window,date):
    from types import SimpleNamespace
    from Stragety.RedisQMT.CrossAssetRotation.research import tactical_year
    provider=SimpleNamespace(sessions=['20260105','20260401'])
    monkeypatch.setattr(tactical_year,'Provider',lambda *args:provider)
    with pytest.raises(ValueError,match='verified session'):
        tactical_year.run(window,.001,from_date=date)


def test_cross_asset_trend_uses_the_complete_fixed_pool_without_reversion():
    import ast
    from pathlib import Path
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v8_CrossAssetTrend as cross
    expected={'159980.SZ','159981.SZ','159985.SZ','518880.SH','513100.SH','513500.SH','159920.SZ'}
    assert set(cross.CODES)==expected
    tree=ast.parse(Path(cross.__file__).read_text(encoding='utf-8'))
    assert not any(isinstance(node,ast.ImportFrom) for node in ast.walk(tree))
    daily={code:pd.DataFrame(dict(close=range(100,180),amount=1e8)) for code in cross.CODES}
    signals=cross.secondary_signals(daily,False)
    assert all(row['good'] and not row['is_reversion'] for row in signals.values())
    assert sum(row['leader'] for row in signals.values())==1


@pytest.mark.parametrize('start,end',[('','20260401'),('20260401','20260105'),('20260105','20270101')])
def test_diagnostic_end_requires_a_verified_ordered_explicit_start(monkeypatch,start,end):
    from types import SimpleNamespace
    from Stragety.RedisQMT.CrossAssetRotation.research import tactical_year
    provider=SimpleNamespace(sessions=['20260105','20260401'])
    monkeypatch.setattr(tactical_year,'Provider',lambda *args:provider)
    with pytest.raises(ValueError,match='Diagnostic end'):
        tactical_year.run('year',.001,from_date=start,until_date=end)
