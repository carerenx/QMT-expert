"""Offline tests; no real account connection or order submission."""
import importlib
from types import SimpleNamespace

import pandas as pd
import pytest

from Stragety.RedisQMT.ReboundReversal import ReboundReversal_v1_Confirmation as policy
from Stragety.RedisQMT.ReboundReversal.core.runtime import intents, synchronize
from Stragety.RedisQMT.A144.core.dual_regime_execution import Journal, new_state


def test_indicators_do_not_change_when_future_prices_change():
    dates = pd.bdate_range('20250101', periods=80).strftime('%Y%m%d')
    close = pd.Series(range(100, 180), index=dates, dtype=float)
    frame = pd.DataFrame(dict(open=close, high=close + 1, low=close - 1,
                              close=close, volume=1000., amount=2e8))
    expected = policy.indicators(frame.iloc[:60])
    frame.loc[dates[60]:, ['close', 'high', 'low']] *= 5
    pd.testing.assert_frame_equal(expected, policy.indicators(frame).iloc[:60])


def test_market_needs_breadth_improvement_and_stabilization():
    close = pd.Series([10., 9., 8., 7., 6., 7., 8., 8., 9., 10.])
    breadth = pd.Series([.2] * 7 + [.3, .3, .3])
    assert policy.market_gate(pd.DataFrame(dict(close=close)), breadth).iloc[-1]
    assert not policy.market_gate(pd.DataFrame(dict(close=close)), breadth * 0 + .3).iloc[-1]


def minute_bars():
    index = pd.date_range('2026-11-16 09:30', periods=16, freq='min').strftime('%Y%m%d%H%M%S')
    frame = pd.DataFrame(dict(open=10., high=10.01, low=9.99, close=10.,
                              volume=100., amount=100000.), index=index)
    frame.loc[index[-1], ['close', 'high', 'volume', 'amount']] = [10.04, 10.04, 200., 200800.]
    return frame


def test_minute_trigger_excludes_signal_bar_from_breakout_and_volume_baselines():
    frame = minute_bars()
    assert policy.minute_trigger(frame)
    assert not policy.minute_trigger(frame.iloc[:15])
    frame.iloc[-1, frame.columns.get_loc('volume')] = 100.
    assert not policy.minute_trigger(frame)


def test_sizing_respects_risk_lots_cash_fees_and_rejects_wide_stop():
    assert policy.size_order(2500., 2500., 10., 9.5, 1250.) == 0
    quantity = policy.size_order(10000., 2000., 10., 9.9, 5000.)
    assert quantity == 100
    assert quantity * .1 <= 10000 * .005
    assert policy.size_order(10000., 5000., 10., 9., 5000.) == 0


def position():
    return dict(entry_date='20261102', processed='20261102', mode='rebound', entry=10.,
        stop=9.6, initial_r=.4, peak=10., age=0, retest=False, added=False, exit_reason='')


def test_reversal_upgrade_cancels_2r_and_stop_only_rises():
    p = position()
    history = pd.DataFrame([dict(close=11., low=10., ma20=10.5, atr=.2,
        reversal=True, ret10=.1, benchmark_ret10=0., below20_twice=False)], index=['20261103'])
    policy.update_position(p, history)
    assert p['mode'] == 'trend' and p['exit_reason'] == '' and p['stop'] == 10.6
    policy.update_position(p, history)
    assert p['age'] == 1
    assert p['retest']


@pytest.mark.parametrize('close,age,expected', [(10.8, 0, '2R'), (10., 4, 'expiry'), (9.5, 0, 'stop')])
def test_rebound_exits(close, age, expected):
    p = position()
    p['age'] = age
    history = pd.DataFrame([dict(close=close, low=close, ma20=10., atr=.2,
        reversal=False, ret10=0., benchmark_ret10=0., below20_twice=False)], index=['20261103'])
    policy.update_position(p, history)
    assert p['exit_reason'] == expected


def test_t1_no_sellable_shares_cannot_create_sell_order(tmp_path):
    code = '600000.SH'
    state = new_state('test', 2500., policy.STRATEGY)
    state['positions'][code] = dict(position(), quantity=100, factor=1., exit_reason='stop')
    state['setups'] = {}
    history = pd.DataFrame([dict(close=10., raw_close=10., open=10., high=10., low=10.,
        ma20=10., atr=.2)], index=['20261102'])
    orders = intents(policy, Journal(tmp_path / 'state.json', state), {code: history}, {},
        ['20261102'], {code: minute_bars()}, {code: dict(quantity=100, sellable=0)},
        2500., '20261102100000', '20261102095900')
    assert orders == []


def test_partial_fill_metadata_and_stop_cooldown_are_restart_safe(tmp_path):
    state = new_state('test', 10000., policy.STRATEGY)
    state['setups'] = {'600000.SH': dict(mode='rebound', stop=9.8, peak=10., age=0,
        retest=False, added=False, factor=1., processed='20261116')}
    journal = Journal(tmp_path / 'state.json', state)
    order = dict(key='test', code='600000.SH', side='BUY', date='20261116',
                 execution_stamp='20261116094600', sleeve='primary')
    journal.apply_fill(order, 100, 1000., 5., '20261116')
    synchronize(journal)
    journal.apply_fill(order, 100, 1000., 0., '20261116')
    synchronize(journal)
    assert state['positions']['600000.SH']['quantity'] == 200
    assert state['positions']['600000.SH']['mode'] == 'rebound'
    state['positions']['600000.SH']['exit_reason'] = 'stop'
    journal.apply_fill(dict(order, side='SELL'), 200, 1900., 5., '20261117')
    synchronize(journal)
    assert state['cooldowns']['600000.SH'] == dict(date='20261117', sessions=3)


def test_entry_is_sized_and_cannot_repeat_same_day_or_touch_external_holding(tmp_path):
    code = '600000.SH'
    state = new_state('test', 10000., policy.STRATEGY)
    state['setups'] = {}
    journal = Journal(tmp_path / 'state.json', state)
    history = pd.DataFrame([dict(close=10., raw_close=10., atr=.2, structure_low=9.9, ret10=.1)], index=['20261113'])
    args = (policy, journal, {code: history}, {code: 'rebound'}, ['20261113', '20261116'], {code: minute_bars()})
    assert intents(*args, {code: dict(quantity=100)}, 3000., '20261116094600', '20261116094500') == []
    orders = intents(*args, {}, 3000., '20261116094600', '20261116094500')
    assert len(orders) == 1 and orders[0]['quantity'] == 200 and orders[0]['side'] == 'BUY'
    assert state['setups'][code]['mode'] == 'rebound'
    assert intents(*args, {}, 3000., '20261116094700', '20261116094600') == []


def test_small_capital_never_adds_even_if_existing_code_is_candidate(tmp_path):
    code = '600000.SH'
    state = new_state('test', 2500., policy.STRATEGY)
    state['setups'] = {}
    p = dict(position(), quantity=100, factor=1., retest=True, mode='trend')
    state['positions'][code] = p
    history = pd.DataFrame([dict(close=10., raw_close=10., open=10., high=10., low=10.,
        ma20=10., atr=.2, ret10=.1)], index=['20261102'])
    assert intents(policy, Journal(tmp_path / 's.json', state), {code: history}, {code: 'trend'},
        ['20261102'], {code: minute_bars()}, {code: dict(quantity=100, sellable=0)},
        2500., '20261102100000', '20261102095900') == []


def test_additive_adjustment_ratio_drift_is_not_a_corporate_action(tmp_path):
    code='600000.SH'
    state=new_state('test',2500.,policy.STRATEGY)
    state['setups']={}
    state['positions'][code]=dict(position(),quantity=100,factor=10./9.99,offset=.01)
    frame=pd.DataFrame([dict(close=10.99,raw_close=11.,open=10.99,high=10.99,low=10.99,
        ma20=10.,atr=.2)],index=['20261102'])
    journal=Journal(tmp_path/'s.json',state)
    assert intents(policy,journal,{code:frame},{},['20261102'],{code:minute_bars()},
        {code:dict(quantity=100,sellable=0)},2500.,'20261102100000','20261102095900')==[]
    frame['raw_close']=11.1
    with pytest.raises(RuntimeError,match='Corporate-action'):
        intents(policy,journal,{code:frame},{},['20261102'],{code:minute_bars()},
            {code:dict(quantity=100,sellable=0)},2500.,'20261102100000','20261102095900')
