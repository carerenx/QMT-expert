"""Offline exchange-adapter checks; never connects to QMT."""
from datetime import datetime

import pandas as pd
import pytest

from backtest.replay_v0628_qmt import Broker, Clock, Selector
from backtest.fiber_lastlot import attribution, fill_stamps, surplus_stats
from Stragety.MiniQMT_Stragety.DayT.DayT_v0683_Surplus import exit_quantity
from Stragety.MiniQMT_Stragety.DayT.DayT_v0681_Overnight import Overnight
from Stragety.MiniQMT_Stragety.DayT.DayT_v0682_CashGate import can_restore
from Stragety.MiniQMT_Stragety.DayT.DayT_v0680_LastLot import protected_size
from Stragety.MiniQMT_Stragety.core.dayt_seed_position import SeedPolicy
from types import SimpleNamespace


def test_last_lot_only_reduces_planned_reverse_sale():
    assert protected_size(100,100,100)==0
    assert protected_size(200,200,100)==100
    assert protected_size(100,400,100)==100
    assert protected_size(200,250,100)==100


def test_surplus_only_sells_above_target_and_ma20_needs_strict_break():
    history = pd.Series([20.]*20)
    assert exit_quantity('trim',200,history)==0
    assert exit_quantity('trim',300,history)==100
    assert exit_quantity('ma20',300,history)==0
    history.iloc[-1] = 19.
    assert exit_quantity('ma20',400,history)==200
    assert exit_quantity('ma20',100,history)==0


def test_surplus_attribution_uses_prior_inventory_through_no_trade_days():
    close = pd.Series([20.,23.,22.,21.],index=['20250102','20250103','20250106','20250107'])
    fills = pd.DataFrame(dict(time=['2025-01-02','2025-01-02','2025-01-06'],
                              position=[200,300,200],label=['A','B','SURPLUS']))
    assert surplus_stats(fills,close,[0.,.5,0.,0.])==dict(extra_days=2,extra_pnl=250.,exits=1,final_shares=200)


def test_cash_gate_requires_round_trip_costs_and_scales_with_order():
    assert not can_restore(100.,100,1000.)
    assert can_restore(100.,100,1016.)
    assert not can_restore(100.,200,1016.)


def test_overnight_waits_for_actual_recovery_and_caps_price():
    policy = Overnight('dip')
    policy.prepare(200,[])
    assert policy.sale is None
    policy.prepare(100,[dict(label='REV-T sell',price=100.)])
    assert policy.limit(99.01,20000.) is None
    assert policy.limit(99.,20000.)==99.
    assert policy.limit(98.,20000.)==98.29
    policy.prepare(100,[])
    assert policy.sale==100. and policy.days==2
    policy.prepare(200,[])
    assert policy.sale is None
    restore = Overnight('restore')
    restore.prepare(100,[dict(label='REV-T sell',price=100.)])
    assert restore.limit(101.,10100.) is None
    assert restore.limit(101.,20000.)==101.3


def test_open_times_match_end_stamped_volume_after_lunch_and_at_close():
    times = pd.Series(['2025-11-25T13:00:00','2025-11-25T14:59:00'])
    assert fill_stamps(times).tolist()==['20251125130100','20251125150000']


def test_excess_split_counts_only_overnight_inventory_for_dividend():
    close = pd.Series([10.,12.,11.],index=['20250102','20250103','20250106'])
    fills = pd.DataFrame(dict(time=['2025-01-02','2025-01-03'],shares=[-200,100],price=[11.,11.]))
    assert attribution(fills,close,[0.,.5,0.])==dict(to_close=300.,carry=-400.,flat_days=1)
    assert attribution(fills.iloc[:0],close,[0.,.5,0.])==dict(to_close=0.,carry=0.,flat_days=0)


def broker():
    codes = ['600000.SH', '000001.SZ']
    daily = {code: pd.DataFrame({'open': [10], 'high': [10], 'low': [10], 'close': [10]}, index=['20251124']) for code in codes}
    minutes = {code: pd.DataFrame({'open': [10, 10], 'high': [10, 10], 'low': [10, 10],
        'close': [10, 10], 'volume': [10000, 10000]}, index=['20251125093100', '20251125093200']) for code in codes}
    b = Broker(None, daily, minutes, {code: {'InstrumentName': code} for code in codes}, ['20251125'])
    b.raw_daily = daily
    b.active_by_day = {'20251125': codes}
    return b


def selector_portfolio(minimum_free_cash=0., reserved=0.):
    return SimpleNamespace(runners={}, reserved_cash=lambda _: reserved, seed=SimpleNamespace(
        policy=SeedPolicy(minimum_free_cash=minimum_free_cash),
        state={'baseline_cash': 100000, 'spent': 49500, 'attempts': {}}))


def test_close_decision_waits_for_subsequent_open_and_charges_fees():
    b = broker()
    assert b.advance() == 'PREOPEN'
    assert b.advance() == 'OPEN'
    assert b.advance() == 'CLOSE'
    oid = b.submit('600000.SH', 100, 'FIX', 10)
    assert b.orders[oid].traded_volume == 0
    b.advance()
    assert b.orders[oid].traded_volume == 100
    assert b.account['cash'] == 100000 - 1000 - 5.01
    assert b.fills[0]['cash'] == b.account['cash']
    assert b.exchanges['600000.SH'].sellable == 0


def test_two_symbols_share_cash_have_distinct_ids_and_obey_t1():
    b = broker()
    for _ in range(3):
        b.advance()
    first = b.submit('600000.SH', 100, 'FIX', 10)
    second = b.submit('000001.SZ', 100, 'FIX', 10)
    assert first != second
    b.advance()
    assert b.account['cash'] == pytest.approx(100000 - 2 * 1005.01)
    b.label = 'FWD-T sell'
    sale = b.submit('600000.SH', -100, 'FIX', 10)
    b.advance()
    b.advance()
    assert b.orders[sale].traded_volume == 0
    b.cancel_order(sale)
    assert b.orders[sale].order_status == 54


def test_wait_does_not_read_next_close_or_future_minute_price():
    b = broker()
    b.minutes['600000.SH'].loc['20251125093200', 'close'] = 99
    for _ in range(3):
        b.advance()
    b.sleep(.5)
    assert Clock.current == datetime(2025, 11, 25, 9, 31, 0, 500000)
    assert b.ticks['600000.SH']['lastPrice'] == 10


def test_open_fill_capacity_uses_previously_completed_volume():
    b = broker()
    b.minutes['600000.SH'].loc['20251125093200', 'volume'] = 1
    for _ in range(3):
        b.advance()
    oid = b.submit('600000.SH', 100, 'FIX', 10)
    b.advance()
    assert b.orders[oid].traded_volume == 100


@pytest.mark.parametrize('previous,current,expected',[(99,1000,0),(1000,99,0),(100,100,100)])
def test_strict_capacity_uses_both_minutes(previous,current,expected):
    b = broker()
    b.strict_volume = True
    b.minutes['600000.SH']['volume'] = [previous,current]
    for _ in range(3):
        b.advance()
    oid = b.submit('600000.SH',100,'FIX',10)
    b.advance()
    assert b.orders[oid].traded_volume==expected
    if expected:
        assert fill_stamps(pd.Series([b.fills[0]['time']])).iat[0]=='20251125093200'


def test_affordable_candidate_does_not_remove_expensive_names_from_ranking(monkeypatch):
    b = broker()
    for frame in b.raw_daily.values():
        frame.loc['20251125'] = [10, 10, 10, 10]
    b.raw_daily['000001.SZ'].loc['20251125', 'low'] = 1
    for _ in range(3):
        b.advance()
    s = Selector(b, {code: ['20251125'] for code in b.minutes}, {'20251125': 2}, 2)
    b.ticks['000001.SZ']['lastPrice'] = 2
    b.ticks['000001.SZ']['lastClose'] = 10
    s.portfolio = selector_portfolio()
    monkeypatch.setattr('backtest.replay_v0628_qmt.calculate_ma_candidate', lambda *args: {'matched': True, 'gap_pct': -4})
    assert set(s.snapshot('20251125')['codes']) == set(b.minutes)


def test_unknown_expensive_name_still_requires_data_when_it_can_block_entry(monkeypatch):
    b = broker()
    for frame in b.raw_daily.values():
        frame.loc['20251125'] = [10, 10, 10, 10]
    b.raw_daily['000001.SZ'].loc['20251125', 'low'] = 1
    for _ in range(3):
        b.advance()
    b.ticks['000001.SZ']['lastPrice'] = 2
    del b.minutes['600000.SH']
    s = Selector(b, {code: ['20251125'] for code in b.raw_daily}, {'20251125': 2}, 2)
    s.portfolio = selector_portfolio()
    monkeypatch.setattr('backtest.replay_v0628_qmt.calculate_ma_candidate', lambda *args: {'matched': True, 'gap_pct': -4})
    assert s.snapshot('20251125') is None
    assert b.missing['codes'] == ['600000.SH']


def test_proven_unaffordable_unknown_cannot_turn_an_unaffordable_first_choice_into_a_buy(monkeypatch):
    b = broker()
    for frame in b.raw_daily.values():
        frame.loc['20251125'] = [10, 10, 10, 10]
    b.raw_daily['000001.SZ'].loc['20251125', 'low'] = 1
    for _ in range(3):
        b.advance()
    b.ticks['000001.SZ']['lastPrice'] = 2
    b.raw_daily['600001.SH'] = b.raw_daily['600000.SH'].copy()
    b.details['600001.SH'] = {'InstrumentName': 'unknown'}
    s = Selector(b, {code: ['20251125'] for code in b.raw_daily}, {'20251125': 3}, 3)
    s.portfolio = selector_portfolio()
    monkeypatch.setattr('backtest.replay_v0628_qmt.calculate_ma_candidate',
        lambda history, price: {'matched': True, 'gap_pct': -price})
    assert s.snapshot('20251125')['codes'][0] == '600000.SH'
    assert b.missing is None
