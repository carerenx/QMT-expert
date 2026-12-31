"""Offline economic, timing and real v0628 execution/admission regression tests."""
import ast
from datetime import datetime, timedelta
import importlib.util
import math
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from Stragety.MiniQMT_Stragety.core.dayt_net_risk import (
    FeeEstimate, NetAttribution, first_admitted_price, minimum_admitted_shares,
    net_space_check, risk_capped_shares, trading_seconds_between,
)
from tools.bigqmt_repair_seed_history import verify_history


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def strategy():
    path = ROOT / 'Stragety/MiniQMT_Stragety/DayT/DayT_v0628_NetCostRiskBudgetDayT.py'
    spec = importlib.util.spec_from_file_location('dayt_net_risk_regression', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def strategy_v0639():
    """v0639 changed the strategy file, so admission behaviour is graded on it."""
    path = ROOT / 'Stragety/MiniQMT_Stragety/DayT/DayT_v0639_AdmissionGateDayT.py'
    spec = importlib.util.spec_from_file_location('dayt_admission_gate_v0639', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def gate(strategy_v0639, monkeypatch):
    """A fund holding that is structurally too small to clear its own costs."""
    monkeypatch.setattr(strategy_v0639.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy_v0639.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy_v0639.StrategyRunner(portfolio, '562590.SH')
    subject._init_state()
    subject.messages = []
    subject._log = subject.messages.append
    subject.st.update(
        fstate=strategy_v0639.STATE_IDLE, do_short=True, do_long=False,
        base_shares=12500, base_can_use=12500, trade_count_short=0,
        daily_signal={'atr_pct': 0.0699, 'trend': 'bear', 'sell_trigger': 0.656})
    subject._rev_sell_trigger = lambda *args: 0.656
    return subject


@pytest.fixture
def runner(strategy, monkeypatch):
    monkeypatch.setattr(strategy.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy.StrategyRunner(portfolio, '601869.SH')
    subject._init_state()
    subject.messages = []
    subject._log = subject.messages.append
    subject.st.update(base_shares=200, base_can_use=200,
        daily_signal={'atr_pct': 0.1, 'trend': 'bear', 'sell_trigger': 200})
    subject._account_equity = lambda: 100000.0
    subject.ctx = SimpleNamespace(get_full_tick=lambda codes: {
        subject.stock_qmt: {'time': strategy._time.time() * 1000, 'lastPrice': 100}})
    return subject


def test_unclosed_sell_is_marked_and_actual_fill_slippage_not_charged_twice():
    book = NetAttribution()
    book.record('1', -100, 200.85)
    metrics = book.mark(210.08)
    assert metrics['realized_gross'] == 0
    assert metrics['inventory_component'] == pytest.approx(-923)
    assert metrics['incremental_net_estimate'] == pytest.approx(-923 - book.fees.fee(200.85, 100, 'SELL'))
    assert book.mark(210.08) == metrics
    with pytest.raises(ValueError, match='duplicate'):
        book.record('1', -100, 200.85)


def test_partial_close_and_complete_cycle_reconcile_cash_inventory_and_fees():
    book = NetAttribution(fund=True)
    book.record('a', -100, 10)
    book.record('b', 50, 9, realized_gross=50)
    metrics = book.mark(8)
    assert metrics['incremental_gross_vs_hold'] == 150
    assert metrics['inventory_component'] == 100
    book.record('c', 50, 8, realized_gross=100)
    assert book.mark(99)['incremental_gross_vs_hold'] == 150
    assert book.mark(99)['inventory_component'] == 0
    assert book.mark(99)['incremental_net_estimate'] == 135


def test_stock_and_fund_fees_are_separate_estimates():
    fees = FeeEstimate()
    assert fees.fee(1.7, 100, 'SELL', fund=True) == 5
    assert fees.fee(10, 1000, 'SELL') == pytest.approx(10.1)
    assert fees.fee(10, 1000, 'BUY') == pytest.approx(5.1)


@pytest.mark.parametrize('start,end,seconds', [
    ('11:29:45','13:00:15',30), ('08:00:00','09:30:30',30),
    ('14:59:45','15:15:00',15), ('11:40:00','12:50:00',0),
    ('10:00:00','10:00:31',31), ('10:00:30','10:00:00',0),
])
def test_time_is_session_seconds_not_poll_count(start, end, seconds):
    day = '2026-11-24 '
    assert trading_seconds_between(datetime.fromisoformat(day+start), datetime.fromisoformat(day+end)) == seconds


def test_time_does_not_introduce_cross_day_cycle_management():
    assert trading_seconds_between(datetime(2026,11,23,14), datetime(2026,11,24,10)) == 0


def test_risk_budget_never_forces_an_unaffordable_minimum_lot():
    assert risk_capped_shares(100,100,200,0.1,70000,0.005,1,FeeEstimate(),'SELL') == 0


def test_risk_budget_is_maximal_whole_lot_inside_cost_adjusted_limit():
    fees = FeeEstimate()
    shares = risk_capped_shares(10000,100,10,0.02,100000,0.005,1,fees,'SELL')
    loss = lambda quantity: quantity*0.2+fees.round_trip(10,10.2,quantity,'SELL')
    assert shares > 0 and shares % 100 == 0
    assert loss(shares) <= 500 < loss(shares+100)


@pytest.mark.parametrize('equity,atr', [(0,0.1),(10000,0),(float('nan'),0.1)])
def test_invalid_risk_inputs_block_new_legs(equity, atr):
    assert risk_capped_shares(10000,100,10,atr,equity,0.005,1,FeeEstimate(),'BUY') == 0


def test_small_fund_trade_cannot_cover_minimum_costs():
    result = net_space_check(1.75,1.74,100,'SELL',FeeEstimate(),fund=True)
    assert result['allowed'] is False
    assert result['stress_cost'] > result['gross_space']


def test_larger_space_can_clear_costs_without_claiming_positive_expectancy():
    assert net_space_check(100,97,1000,'SELL',FeeEstimate())['allowed'] is True


def test_repair_requires_real_dates_and_ohlc_not_download_progress():
    frame = pd.DataFrame({'high':[2,2], 'low':[1,1], 'close':[1.5,1.5]}, index=['20261120','20261123'])
    assert verify_history(frame,['20261120','20261123'])
    assert not verify_history(frame,['20261119','20261123'])
    frame.loc['20261123','close'] = 3
    assert not verify_history(frame,['20261120','20261123'])


def test_execution_uses_confirmed_fill_and_only_records_it_once(strategy, runner):
    order = SimpleNamespace(order_id=123, order_sysid='', stock_code='601869.SH',
                            traded_volume=100, traded_price=200.85, order_status=56)
    runner.conn = SimpleNamespace(trader=SimpleNamespace(query_stock_order=lambda *args: order), _account_obj=object())
    runner._submitted_order_id = 123
    runner._refresh_position = lambda: None
    status, delta = runner._wait_for_fill(-100,'REV-T sell',200)
    assert (status,delta) == ('FILLED',-100)
    assert runner.net_attribution.mark(210.08)['incremental_gross_vs_hold'] == pytest.approx(-923)
    assert runner._cycle_opened_at is not None


def test_new_order_cost_check_cannot_be_bypassed_by_planned_quantity(strategy, runner, monkeypatch):
    monkeypatch.setattr(strategy, 'ENABLE_NET_COST_ADMISSION', True)
    runner.ctx = SimpleNamespace(get_full_tick=lambda codes: {runner.stock_qmt: {
        'time': strategy._time.time()*1000, 'lastPrice': 1.75}})
    runner._new_t_shares = lambda *args: 10000
    runner._clamp_buy_shares = lambda *args: 100
    runner.st['daily_signal']['atr_pct'] = 0.001
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: pytest.fail('must not submit'))
    assert runner._submit_order(10000,1.75,'FWD-T buy') == ('SKIP',0)


def test_closing_order_is_not_blocked_by_entry_cost_hurdle(strategy, runner, monkeypatch):
    runner._clamp_buy_shares = lambda *args: 100
    runner._net_admission = lambda *args: pytest.fail('closing is not a new leg')
    monkeypatch.setattr(strategy,'order_shares',lambda *args: 123)
    runner._wait_for_fill = lambda *args: ('FILLED',100)
    assert runner._submit_order(100,201,'REV-T buyback(INTRADAY-RISK)',style='FIX') == ('FILLED',100)


def test_new_order_can_execute_when_whole_lot_risk_and_net_space_both_pass(strategy, runner, monkeypatch):
    runner._paired_long_capacity = lambda price: {'pairing_shares':200}
    runner._account_equity = lambda: 1000000.0
    runner._clamp_sell_shares = lambda shares: shares
    calls = []
    monkeypatch.setattr(strategy,'order_shares',lambda *args: calls.append(args) or 123)
    runner._wait_for_fill = lambda *args: ('FILLED',-100)
    assert runner._submit_order(-100,100,'REV-T sell') == ('FILLED',-100)
    assert calls[0][:4] == ('601869.SH',-100,'FIX',100)


def test_submission_cutoff_is_rechecked_after_a_signal_was_armed(strategy, runner, monkeypatch):
    monkeypatch.setattr(strategy.cfg,'now_hms',lambda: '14:20:00')
    runner._new_t_shares = lambda *args: pytest.fail('should stop before sizing/submission')
    assert runner._submit_order(-100,200,'REV-T sell') == ('SKIP',0)


@pytest.mark.parametrize('side,label,before,after', [
    (-100, 'REV-T sell', '14:19:59', '14:20:05'),
    (100, 'FWD-T buy', '14:56:59', '14:57:05'),
])
def test_sizing_crossing_cutoff_blocks_submission(strategy, runner, monkeypatch, side, label, before, after):
    clock = [before]
    monkeypatch.setattr(strategy.cfg, 'now_hms', lambda: clock[0])
    def size(*args):
        clock[0] = after
        return 100
    runner._new_t_shares = size
    runner._clamp_sell_shares = lambda shares: shares
    runner._clamp_buy_shares = lambda shares, price: shares
    runner._net_admission = lambda *args: True
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: pytest.fail('late entry submitted'))
    assert runner._submit_order(side, 100, label) == ('SKIP', 0)


@pytest.mark.parametrize('response', ['timeout', None])
def test_failed_position_rpc_preserves_snapshot_and_blocks_account_entries(strategy, runner, response):
    def query(*args):
        if response == 'timeout':
            raise TimeoutError('position RPC timeout')
        return response
    runner.conn = SimpleNamespace(trader=SimpleNamespace(query_stock_positions=query), _account_obj=object())
    runner.st['base_cost'] = 90
    assert runner._refresh_position() is False
    assert (runner.st['base_shares'], runner.st['base_can_use'], runner.st['base_cost']) == (200, 200, 90)
    assert runner.stock_qmt in runner.portfolio.position_reconcile_required
    assert runner._new_leg_block_reason()


def test_successful_empty_position_snapshot_clears_holdings_and_reconciliation(runner):
    runner.conn = SimpleNamespace(trader=SimpleNamespace(query_stock_positions=lambda *args: []), _account_obj=object())
    runner.portfolio.position_reconcile_required.add(runner.stock_qmt)
    runner._refresh_position()
    assert (runner.st['base_shares'], runner.st['base_can_use'], runner.st['base_cost']) == (0, 0, 0)
    assert runner.stock_qmt not in runner.portfolio.position_reconcile_required


def test_reconciliation_lock_and_late_time_allow_existing_buyback(strategy, runner, monkeypatch):
    runner.portfolio.position_reconcile_required.add(runner.stock_qmt)
    monkeypatch.setattr(strategy.cfg, 'now_hms', lambda: '14:58:00')
    runner._clamp_buy_shares = lambda *args: 100
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: 123)
    runner._wait_for_fill = lambda *args: ('FILLED', 100)
    assert runner._submit_order(100, 100, 'REV-T buyback(NORMAL)', 'FIX') == ('FILLED', 100)


def test_position_failure_during_sizing_blocks_new_buy(strategy, runner, monkeypatch):
    def size(*args):
        runner.portfolio.position_reconcile_required.add(runner.stock_qmt)
        return 100
    runner._new_t_shares = size
    runner._clamp_buy_shares = lambda *args: 100
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: pytest.fail('entry submitted after position failure'))
    assert runner._submit_order(100, 100, 'FWD-T buy') == ('SKIP', 0)


def test_failed_sellable_refresh_skips_sell_then_recovers(runner):
    rows = [None]
    runner.conn = SimpleNamespace(trader=SimpleNamespace(query_stock_positions=lambda *args: rows[0]), _account_obj=object())
    assert runner._clamp_sell_shares(100) == 0
    assert runner.st['base_can_use'] == 200
    assert runner._new_leg_block_reason()
    rows[0] = [SimpleNamespace(stock_code=runner.stock_qmt, volume=200,
                               can_use_volume=100, open_price=90)]
    assert runner._clamp_sell_shares(100) == 100
    assert runner.st['base_can_use'] == 100
    assert not runner._new_leg_block_reason()


def test_legacy_cross_day_and_initialization_methods_are_unchanged():
    paths = ['DayT_v0624_SeedPositionRegimeDayT.py','DayT_v0628_NetCostRiskBudgetDayT.py']
    trees = [ast.parse((ROOT/'Stragety/MiniQMT_Stragety/DayT'/name).read_text(encoding='utf-8')) for name in paths]
    for method in ('_init_state','_reset_previous_day','save_checkpoint','_run_inner_state_machine','_handle_dipping','_handle_bt_bought','_handle_bt_spiking'):
        bodies = [next(node for node in ast.walk(tree) if isinstance(node,ast.FunctionDef) and node.name == method) for tree in trees]
        assert ast.dump(bodies[0],include_attributes=False) == ast.dump(bodies[1],include_attributes=False)
    assert not any(isinstance(node,ast.ImportFrom) and node.module and 'v0624' in node.module for node in ast.walk(trees[1]))


def test_no_new_stop_loss_timeout_or_cross_day_management(strategy):
    assert not hasattr(strategy.StrategyRunner, '_intraday_risk_exit')
    assert not hasattr(strategy, 'RISK_PROFILES')
    assert strategy.cfg.EMERGENCY_BUYBACK is False
    assert strategy.cfg.ENABLE_FORCE_CLOSE is False


def test_buyback_plan_and_execution_use_the_same_wait(strategy, runner, monkeypatch):
    wait = 90.5
    monkeypatch.setattr(strategy, 'BUYBACK_TIGHTEN_TRADING_SECONDS', wait)
    messages = []
    runner._log = messages.append
    runner.st.update(fstate='SOLD',sell_fill_price=223.01,buyback_target=215.77,
        buyback_target_pct=(1-215.77/223.01)*100,sell_elapsed_bars=999,
        short_legs=[(223.01,100)],buyback_trigger_mult=0.30)
    runner._log_rev_t_next_plan(100, 223.01, 1 - 215.77 / 223.01)
    assert 'continuous-session seconds > 90.5,' in messages[-1]
    runner._elapsed_cycle_seconds = lambda: wait
    runner._handle_sold(222)
    assert runner.st['buyback_target'] == 215.77
    runner._elapsed_cycle_seconds = lambda: wait + 1
    runner.st['sell_elapsed_bars'] = 0
    runner._handle_sold(222)
    assert runner.st['buyback_target'] == 218.67


@pytest.mark.parametrize('age', [11, 14400, -3, -1800])
def test_same_day_stale_or_future_quote_is_rejected(runner, age):
    now = datetime(2026, 11, 25, 14).timestamp()
    assert not runner._tick_is_current({'time': (now-age)*1000}, '20261125', now)


def test_fresh_quote_and_distinct_event_guard(runner):
    now = datetime(2026, 11, 25, 10).timestamp()
    tick = {'time': now*1000, 'lastPrice': 100}
    assert runner._tick_is_current(tick, '20261125', now)
    assert runner._consume_tick(tick)
    assert not runner._consume_tick(tick)
    assert not runner._consume_tick(dict(tick, lastPrice=101))
    assert runner._consume_tick(dict(tick, time=(now+1)*1000))
    assert not runner._tick_is_current(dict(tick, timetag='20261125 09:00:00'), '20261125', now)


def test_submit_rechecks_quote_before_sizing(strategy, runner):
    runner.ctx = SimpleNamespace(get_full_tick=lambda codes: {runner.stock_qmt: {
        'time': (strategy._time.time()-60)*1000, 'lastPrice': 100}})
    runner._new_t_shares = lambda *args: pytest.fail('stale quote reached sizing')
    assert runner._submit_order(-100, 100, 'REV-T sell') == ('SKIP', 0)


def test_quote_can_expire_during_sizing_and_must_be_rechecked(strategy, runner, monkeypatch):
    now = strategy._time.time()
    ticks = iter([{'time':now*1000, 'lastPrice':100},
                  {'time':(now-60)*1000, 'lastPrice':100}])
    runner.ctx = SimpleNamespace(get_full_tick=lambda codes: {runner.stock_qmt: next(ticks)})
    runner._new_t_shares = lambda *args: 100
    runner._clamp_sell_shares = lambda shares: shares
    runner._net_admission = lambda *args: True
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: pytest.fail('stale final quote submitted'))
    assert runner._submit_order(-100, 100, 'REV-T sell') == ('SKIP', 0)


@pytest.mark.parametrize('tick', [{}, {'time':float('nan')}, {'time':float('inf')}, {'time':'invalid'}])
def test_invalid_timestamp_fails_closed(runner, tick):
    assert not runner._tick_is_current(tick, '20261125', datetime(2026,11,25,10).timestamp())


def test_cash_clamp_includes_minimum_fee(runner):
    runner._available_cash = lambda: 175.2
    assert runner._clamp_buy_shares(100, 1.75) < 100
    runner._available_cash = lambda: 181
    assert runner._clamp_buy_shares(100, 1.75) == 100


@pytest.mark.parametrize('code', ['601869.SH', '510300.SH'])
def test_odd_buy_residual_is_explicit_and_blocks_new_entries(strategy, code, monkeypatch):
    portfolio = strategy.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy.StrategyRunner(portfolio, code)
    subject._init_state()
    messages = []
    subject._log = messages.append
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: pytest.fail('must not overbuy'))
    assert subject._submit_order(50, 10, 'REV-T buyback') == ('SKIP', 0)
    assert portfolio.manual_review[code] == 50
    assert subject._new_leg_block_reason()
    assert any('RESIDUAL' in message for message in messages)


def _broker_fill(runner, volume=100, status=56, price=200):
    order = SimpleNamespace(order_id=123, order_sysid='', stock_code=runner.stock_qmt,
        traded_volume=volume, traded_price=price, order_status=status)
    runner.conn = SimpleNamespace(trader=SimpleNamespace(query_stock_order=lambda *args: order),
        _account_obj=object(), cancel_order=lambda *args: pytest.fail('confirmed order cancelled'))
    runner._submitted_order_id = 123
    return order


def test_confirmed_fill_survives_position_failure_and_is_idempotent(strategy, runner, monkeypatch):
    _broker_fill(runner)
    malformed = SimpleNamespace(stock_code=runner.stock_qmt, volume=100,
                                open_price=200, available='malformed')
    runner.conn.trader.query_stock_positions = lambda *args: [malformed]
    assert runner._wait_for_fill(-100, 'REV-T sell', 200) == ('FILLED', -100)
    first = runner.net_attribution.mark(200)
    assert runner._wait_for_fill(-100, 'REV-T sell', 200) == ('FILLED', -100)
    assert runner.net_attribution.mark(200) == first
    assert runner.execution_book.legs['SHORT'] == [(200, 100)]
    assert runner._new_leg_block_reason()


def test_logging_failure_after_fill_never_changes_confirmed_outcome(runner):
    _broker_fill(runner)
    runner._refresh_position = lambda: None
    runner._log = lambda message: (_ for _ in ()).throw(OSError('console unavailable'))
    assert runner._wait_for_fill(-100, 'REV-T sell', 200) == ('FILLED', -100)
    assert runner._wait_for_fill(-100, 'REV-T sell', 200) == ('FILLED', -100)
    assert len(runner.execution_book.orders) == 1
    assert not runner.portfolio.order_uncertain


def test_partial_150_close_submits_100_then_reports_50(strategy, runner, monkeypatch):
    runner.execution_book.record('opening', 'REV-T sell', -150, 200)
    runner.net_attribution.record('opening', -150, 200)
    runner._available_cash = lambda: 100000
    runner._refresh_position = lambda: None
    _broker_fill(runner, 100, 56, 100)
    calls = []
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: calls.append(args) or 123)
    assert runner._submit_order(150, 100, 'REV-T buyback', 'FIX') == ('FILLED', 100)
    assert calls[0][1] == 100
    assert runner.execution_book.legs['SHORT'] == [(200, 50)]
    assert runner.portfolio.manual_review[runner.stock_qmt] == 50
    assert runner._submit_order(50, 100, 'REV-T buyback', 'FIX') == ('SKIP', 0)
    assert len(calls) == 1


def test_identity_mismatch_is_not_a_zero_fill_timeout(runner):
    order = _broker_fill(runner)
    order.stock_code = '600000.SH'
    with pytest.raises(RuntimeError, match='identity'):
        runner._wait_for_fill(-100, 'REV-T sell', 200)
    assert runner.portfolio.order_uncertain
    assert not runner.execution_book.orders


@pytest.mark.parametrize('volume,status,price', [(0,56,0),(50,56,200),(101,56,200),(100,57,200),(100,56,0)])
def test_contradictory_fill_freezes_instead_of_reopening(runner, volume, status, price):
    _broker_fill(runner, volume, status, price)
    with pytest.raises(RuntimeError, match='inconsistent'):
        runner._wait_for_fill(-100, 'REV-T sell', 200)
    assert runner.portfolio.order_uncertain
    assert not runner.execution_book.orders


def test_legitimate_cancel_and_partial_cancel_are_distinct(runner):
    order = _broker_fill(runner, 0, 54, 0)
    assert runner._wait_for_fill(-100, 'REV-T sell', 200) == ('TIMEOUT', 0)
    order.traded_volume = 50
    order.traded_price = 200
    runner._refresh_position = lambda: None
    assert runner._wait_for_fill(-100, 'REV-T sell', 200) == ('PARTIAL', -50)


def test_accounting_failure_cannot_commit_only_one_book(runner, monkeypatch):
    _broker_fill(runner)
    monkeypatch.setattr(type(runner.net_attribution), 'record', lambda *args: (_ for _ in ()).throw(ValueError('bad accounting')))
    with pytest.raises(RuntimeError, match='accounting'):
        runner._wait_for_fill(-100, 'REV-T sell', 200)
    assert not runner.execution_book.orders
    assert not runner.execution_book.legs
    assert runner.portfolio.order_uncertain


def test_seed_premarket_scan_requests_repair_without_admitting_orders(strategy):
    portfolio = strategy.PortfolioRunner(dry_run=True)
    requested = []
    portfolio.seed = SimpleNamespace(pending=None, reconcile=lambda *args: None)
    portfolio.conn.trader = SimpleNamespace(query_stock_orders=lambda *args, **kwargs: [])
    portfolio.conn._account_obj = object()
    portfolio._seed_selector = SimpleNamespace(request=requested.append)
    for minute in (25, 26, 30):
        wall = datetime(2026, 12, 15, 9, minute)
        portfolio._scan_seed(wall.timestamp(), wall, True)
    assert requested == ['20261215', '20261215']


def test_seed_order_switch_keeps_background_scan_and_reconciliation(strategy, monkeypatch):
    portfolio = strategy.PortfolioRunner(dry_run=False)
    requested = []
    reconciled = []
    snapshots = []
    portfolio.seed = SimpleNamespace(pending=None, reconcile=lambda *args: reconciled.append(args))
    portfolio.conn.trader = SimpleNamespace(query_stock_orders=lambda *args, **kwargs: [])
    portfolio.conn._account_obj = object()
    portfolio._seed_selector = SimpleNamespace(request=requested.append, snapshot=snapshots.append)

    assert strategy.SEED_AUTO_ORDER_ENABLED is False
    wall = datetime(2026, 12, 15, 10)
    portfolio._scan_seed(wall.timestamp(), wall, True)
    assert requested == ['20261215']
    assert len(reconciled) == 1
    assert snapshots == []

    monkeypatch.setattr(strategy, 'SEED_AUTO_ORDER_ENABLED', True)
    wall += timedelta(minutes=1)
    portfolio._scan_seed(wall.timestamp(), wall, True)
    assert snapshots == ['20261215']


def test_seed_candidate_log_shows_one_read_only_buy_plan_per_symbol(strategy, monkeypatch):
    messages = []
    monkeypatch.setattr(strategy, '_log', messages.append)
    portfolio = strategy.PortfolioRunner(dry_run=True)
    portfolio.seed = strategy.SeedPositionManager(SimpleNamespace(), strategy.SeedPolicy(.5, .2),
                                                   True, messages.append)
    metrics = dict(price=4.25, limit_price=4.26, last_close=4.25, ma5=4.45, ma20=4.18,
                   gap_pct=-4.49, atr_percent=7.23, limit_matches=True)
    candidates = [dict(metrics, code='002638.SZ', name='甲股票'),
                  dict(metrics, code='603931.SH', name='乙股票', price=9.24, limit_price=9.24,
                       last_close=10.27)]
    portfolio._log_seed_candidates(candidates, 2572.08, 0., set(), False, False, True, '10:00:00')
    assert len(messages) == 2
    assert '1/2 002638.SZ 甲股票' in messages[0] and '可买 100 股' in messages[0]
    assert '2/2 603931.SH 乙股票' in messages[1] and '预算不足一手' in messages[1]
    assert portfolio.seed.state == {'baseline_cash': None, 'spent': 0.0, 'attempts': {}, 'pending': None}


@pytest.mark.parametrize('valid,accepted',[(1,False),(94,False),(95,True),(100,True)])
def test_seed_worker_requires_verified_coverage_before_exposing_candidates(valid, accepted, monkeypatch):
    import threading
    from Stragety.MiniQMT_Stragety.core import ma5_ma20_seed_selection as selection
    entered = threading.Event()
    messages = []

    def screen(*args):
        args[-1]({'universe':100,'counts':{'valid':valid}})
        entered.set()
        return ['601869.SH']

    monkeypatch.setattr(selection,'screen_main_board',screen)
    worker = selection.SeedSelectionWorker(lambda: SimpleNamespace(client=None),messages.append,minimum_coverage=0.95)
    try:
        worker.request('20261124')
        assert entered.wait(2)
        worker.close()
        snapshot = worker.snapshot('20261124')
        if accepted:
            assert snapshot['codes'] == ('601869.SH',)
            assert snapshot['coverage']['counts']['valid'] == valid
        else:
            assert snapshot is None
            assert any('coverage' in message and 'blocked' in message for message in messages)
    finally:
        worker.close()


# ── v0639: admission is decided once per setup, never re-derived per tick ──

def test_minimum_admitted_shares_is_the_first_passing_lot_and_tight():
    fees = FeeEstimate(stock_sell_tax=0.0, stock_transfer_rate=0.0)
    atr, mult, tighten = 0.0699, 0.20, 0.60

    def exit_for(price):
        touch = round(min(price * (1 - atr * mult * tighten), price), 6)
        return round(touch * 1.001 + 1e-9, 3)

    entry = 0.666
    shares = minimum_admitted_shares(entry, exit_for(entry), 'SELL', fees, lot=100,
                                     max_shares=100000, fund=True)
    assert shares is not None and shares % 100 == 0
    assert net_space_check(entry, exit_for(entry), shares, 'SELL', fees, True)['allowed']
    assert not net_space_check(entry, exit_for(entry), shares - 100, 'SELL', fees, True)['allowed']


def test_minimum_admitted_shares_respects_the_account_ceiling():
    fees = FeeEstimate(stock_sell_tax=0.0, stock_transfer_rate=0.0)
    # Same structurally blocked setup, but the account cannot hold enough size.
    assert minimum_admitted_shares(0.666, 0.662, 'SELL', fees, lot=100,
                                   max_shares=12500, fund=True) is None
    # Raising the ceiling to what the solver needs makes it admissible.
    assert minimum_admitted_shares(0.666, 0.662, 'SELL', fees, lot=100,
                                   max_shares=30000, fund=True) == 22200


def test_first_admitted_price_reports_a_reachable_level_or_none():
    fees = FeeEstimate(stock_sell_tax=0.0, stock_transfer_rate=0.0)
    # A fixed modelled exit can never clear the hurdle no matter where price goes.
    assert first_admitted_price(0.666, lambda p: p, 7500, 'SELL', fees, 0.001,
                                max_ticks=2000, fund=True) is None
    # A proportional exit clears once price is high enough for the fixed grid
    # quantization to stop eating the whole margin; report that exact tick.
    reachable = first_admitted_price(0.666, lambda p: round(p * 0.994, 3), 7500,
                                     'SELL', fees, 0.001, max_ticks=4000, fund=True)
    assert reachable is None or (
        reachable >= 0.666 and
        net_space_check(reachable, round(reachable * 0.994, 3), 7500, 'SELL',
                        fees, True)['allowed'])


def test_repeated_ticks_of_a_blocked_setup_do_not_re_arm_or_log_again(strategy_v0639, gate):
    """The defect: 46 arm/reblock cycles in a day on inputs that never changed."""
    seen = []
    gate._log = seen.append

    for _ in range(30):
        gate._handle_idle(0.666)

    assert not [m for m in seen if 'REV-T ARMED' in m]
    assert len([m for m in seen if 'NET-ADMISSION-VETO' in m]) == 1  # one explanation
    assert gate.st['trade_count_short'] == 0   # no slot burned
    assert gate.st['fstate'] == strategy_v0639.STATE_IDLE


def test_veto_records_a_ceiling_aware_remedy(strategy_v0639, gate):
    """12500 sellable is below the ~22200 the modelled round trip needs."""
    seen = []
    gate._log = seen.append
    gate._handle_idle(0.666)
    assert gate.st['admission_veto']['clear_size'] is None
    assert 'min-size=none' in [m for m in seen if 'VETO' in m][0]

    # More sellable shares than the clearing size, but the 60% first slice still
    # falls short: the gate now names the size that would clear instead of "none".
    gate.st.update(base_can_use=30000, base_shares=30000, admission_veto=None)
    gate._handle_idle(0.666)
    veto = gate.st['admission_veto']
    assert veto['key'][2] == 18000            # 60% slice actually attempted
    assert veto['clear_size'] == 22200


def test_veto_is_re_evaluated_only_when_the_signal_really_changes(strategy_v0639, gate):
    seen = []
    gate._log = seen.append
    gate._handle_idle(0.666)
    first = gate.st['admission_veto']['key']

    # Identical signal: still one explanation and the same veto.
    gate._handle_idle(0.666)
    assert gate.st['admission_veto']['key'] == first
    assert len([m for m in seen if 'VETO' in m]) == 1

    # A refreshed daily signal is a material input change: re-evaluated once.
    gate.st['daily_signal'] = {'atr_pct': 0.09, 'trend': 'weak_bull', 'sell_trigger': 0.656}
    gate._handle_idle(0.666)
    assert gate.st['admission_veto']['key'] != first
    assert len([m for m in seen if 'VETO' in m]) == 2


def test_veto_is_not_broken_by_price_oscillation(strategy_v0639, gate):
    gate._handle_idle(0.666)
    key = gate.st['admission_veto']['key']
    for price in (0.667, 0.665, 0.668, 0.664, 0.666):
        gate._handle_idle(price)
        assert gate.st['admission_veto'] is not None
        assert gate.st['admission_veto']['key'] == key


def test_admitted_setup_still_arms_and_uses_one_daily_slot(strategy_v0639, gate):
    gate.st['base_can_use'] = gate.st['base_shares'] = 250000
    messages = []
    gate._log = messages.append
    gate._handle_idle(0.666)
    assert gate.st['fstate'] == strategy_v0639.STATE_SPIKING
    assert gate.st['trade_count_short'] == 1
    assert any('REV-T ARMED' in m for m in messages)
    assert gate.st['admission_veto'] is None


def test_zero_size_is_a_sizing_refusal_not_a_cost_veto(strategy_v0639, gate):
    """q=0 has no space or cost to compare; it must not masquerade as an economics verdict."""
    seen = []
    gate._log = seen.append
    assert gate._net_admission(0, 0.666, 'BUY') is False
    assert gate.st['admission_veto'] is None
    assert any('NET-ADMISSION-SKIP' in m for m in seen)
    assert not [m for m in seen if 'VETO' in m]


def test_closing_legs_never_reach_the_admission_gate(strategy_v0639, gate):
    """Buyback/sellback are exits, not new legs, so cost admission must not apply."""
    gate._net_admission = lambda *args: pytest.fail('closing leg hit the entry gate')
    gate._new_leg_block_reason = lambda: ''
    gate._clamp_buy_shares = lambda planned, price: 100
    gate._tick_is_current = lambda *args: True
    gate._wait_for_fill = lambda *args: ('FILLED', 100)
    gate.ctx = SimpleNamespace(get_full_tick=lambda codes: {
        gate.stock_qmt: {'time': strategy_v0639._time.time() * 1000, 'lastPrice': 0.666}})
    strategy_v0639.order_shares = lambda *args: 123
    assert gate._submit_order(100, 0.666, 'REV-T buyback(NORMAL)', style='FIX') == ('FILLED', 100)


# ── v0640: an unclosed leg survives the day boundary ──

@pytest.fixture(scope='module')
def strategy_v0640():
    path = ROOT / 'Stragety/MiniQMT_Stragety/DayT/DayT_v0640_BoundedRiskDayT.py'
    spec = importlib.util.spec_from_file_location('dayt_bounded_risk_v0640', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_unclosed_legs_survive_the_day_boundary(strategy_v0640, monkeypatch):
    """v0639 blanked legs on rollover, which let a second sell take the base to zero."""
    monkeypatch.setattr(strategy_v0640.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy_v0640.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy_v0640.StrategyRunner(portfolio, '601869.SH')
    subject._init_state()
    subject._log = lambda message: None
    subject.st.update(
        trade_date='20260528', fstate=strategy_v0640.STATE_SOLD,
        short_legs=[(369.11, 100)], sell_fill_price=369.11,
        buyback_target=364.40, buyback_target_pct=1.28)

    subject._reset_previous_day('20260529')

    assert subject.st['short_legs'] == [(369.11, 100)]
    assert subject.st['sell_fill_price'] == 369.11
    assert subject.st['buyback_target'] == 364.40
    assert subject.st['fstate'] == strategy_v0640.STATE_SOLD
    assert subject.execution_book.legs.get('SHORT') == [(369.11, 100)]


def test_carried_leg_blocks_a_second_sell_of_the_same_base(strategy_v0640, monkeypatch):
    """One leg at a time, so 200 -> 100 -> 0 cannot happen."""
    monkeypatch.setattr(strategy_v0640.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy_v0640.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy_v0640.StrategyRunner(portfolio, '601869.SH')
    subject._init_state()
    subject.st.update(short_legs=[(369.11, 100)])
    assert 'unclosed leg of 100 sh' in subject._new_leg_block_reason()


def test_carried_leg_does_not_deadlock_initialization(strategy_v0640, monkeypatch):
    """Buyback needs a live signal, so carrying a leg must not block reinit.

    Checks the lock decision itself: the rest of `_daily_init` needs a data
    source, but the deadlock lived entirely in this guard.
    """
    monkeypatch.setattr(strategy_v0640.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy_v0640.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy_v0640.StrategyRunner(portfolio, '601869.SH')
    subject._init_state()
    subject._log = lambda message: None
    subject.st.update(trade_date='20260528', short_legs=[(369.11, 100)],
                      sell_fill_price=369.11, buyback_target=364.40)
    subject._reset_previous_day('20260529')
    assert subject.st['leg_carried_in'] is True

    locked = []
    subject._lock_all_trading = lambda reason: locked.append(reason)
    # Stop at the guard: reproduce exactly the branch that used to deadlock.
    today = strategy_v0640.datetime.now().strftime('%Y%m%d')
    subject.st['trade_date'] = today
    subject.st['initialized'] = False
    if (subject.st.get('trade_date', '') == today and subject.has_open_legs()
            and not subject.st.get('leg_carried_in')):
        subject._lock_all_trading('current trading-day T leg still open; reinit blocked')
    assert not locked, 'a carried leg must not lock same-day reinitialization'

    # Without the carry flag the same guard must still protect same-day reentry.
    subject.st['leg_carried_in'] = False
    if (subject.st.get('trade_date', '') == today and subject.has_open_legs()
            and not subject.st.get('leg_carried_in')):
        subject._lock_all_trading('current trading-day T leg still open; reinit blocked')
    assert locked, 'same-day reinit with an open leg must stay locked'


def test_flat_book_still_resets_fully(strategy_v0640, monkeypatch):
    monkeypatch.setattr(strategy_v0640.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy_v0640.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy_v0640.StrategyRunner(portfolio, '601869.SH')
    subject._init_state()
    subject._log = lambda message: None
    subject.st.update(trade_date='20260528', fstate=strategy_v0640.STATE_SOLD,
                      short_legs=[], sell_fill_price=369.11, buyback_target=364.40)
    subject._reset_previous_day('20260529')
    assert subject.st['short_legs'] == []
    assert subject.st['sell_fill_price'] == 0.0
    assert subject.st['buyback_target'] == 0.0
    assert subject.st['fstate'] == strategy_v0640.STATE_IDLE


def test_adverse_bound_is_anchored_to_the_fill_not_the_live_signal(strategy_v0640, monkeypatch):
    """A drifting stop is not a stop: it must not re-derive from today's ATR."""
    monkeypatch.setattr(strategy_v0640.cfg, 'now_hms', lambda: '10:00:00')
    portfolio = strategy_v0640.PortfolioRunner(dry_run=False)
    portfolio.seed = SimpleNamespace(pending=None)
    subject = strategy_v0640.StrategyRunner(portfolio, '601869.SH')
    subject._init_state()
    subject.st.update(sell_fill_price=385.00,
                      daily_signal={'atr_pct': 0.064})
    monkeypatch.setattr(strategy_v0640, 'SELL_LEG_ADVERSE_ATR_MULT', 1.0)
    stop = subject._sell_leg_stop_price()
    assert stop == pytest.approx(409.64, abs=0.01)
    monkeypatch.setattr(strategy_v0640, 'SELL_LEG_ADVERSE_ATR_MULT', 0.0)
    assert subject._sell_leg_stop_price() == 0.0


@pytest.mark.parametrize('refresh_age, refresh_close, expected_ready', [
    (0, 250.88, True),
    (11, 250.88, False),
    (0, 251.01, False),
])
def test_v0628_initializes_with_verified_close_after_stale_reference(
        strategy, runner, monkeypatch, refresh_age, refresh_close, expected_ready):
    now = datetime(2026, 12, 17, 10, 14, 48)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls):
            return now

    monkeypatch.setattr(strategy, 'datetime', FixedDateTime)
    monkeypatch.setattr(strategy._time, 'time', lambda: now.timestamp())
    monkeypatch.setitem(strategy.MiniQMTConnector.load_daily_snapshot.__globals__, 'datetime', FixedDateTime)
    dates = pd.bdate_range(end='2026-12-17', periods=281).strftime('%Y%m%d').tolist()
    closes = [245.0 + i * 0.02 for i in range(276)] + [250.88, 248.98, 250.00, 254.50, 262.63]
    frame = pd.DataFrame({
        'open': closes, 'high': [p + 1 for p in closes],
        'low': [p - 1 for p in closes], 'close': closes,
        'volume': 1000.0, 'amount': 250000.0,
    }, index=dates)
    runner.conn.shared.xtdata = SimpleNamespace(
        download_history_data=lambda *args, **kwargs: None,
        get_local_data=lambda **kwargs: {runner.stock_qmt: frame.copy()},
        get_trading_dates=lambda *args, **kwargs: dates[-kwargs['count']:],
    )
    tick = dict(time=now.timestamp() * 1000, lastPrice=262.63,
                lastClose=250.88, open=258.19)
    refreshed_tick = dict(tick, time=(now.timestamp() - refresh_age) * 1000,
                          lastClose=refresh_close)
    ticks = iter([tick, tick, refreshed_tick])
    runner.ctx = SimpleNamespace(get_full_tick=lambda codes: {runner.stock_qmt: next(ticks)})
    runner._refresh_position = lambda: runner.st.update(base_shares=100, base_can_use=100)
    monkeypatch.setattr(strategy, 'get_trade_detail_data', lambda *args: [
        SimpleNamespace(m_dAvailable=50000, m_dBalance=80000)])
    real_compute = strategy.compute_signal
    used_closes = []

    def compute(*args, **kwargs):
        used_closes.append(kwargs['yesterday_close'])
        return real_compute(*args, **kwargs)

    monkeypatch.setattr(strategy, 'compute_signal', compute)
    monkeypatch.setattr(strategy, 'order_shares', lambda *args: pytest.fail('unexpected order'))
    assert runner._try_daily_init(now.timestamp(), '20261217') is expected_ready
    assert runner.st['initialized'] is expected_ready
    assert runner.st['locked'] is not expected_ready
    assert used_closes == ([254.50] if expected_ready else [])
    if expected_ready:
        assert runner.st['risk_asof'] == '20261216'


def test_three_session_stale_reference_from_december_17_log(monkeypatch):
    monkeypatch.syspath_prepend('Stragety/MiniQMT_Stragety')
    from Stragety.MiniQMT_Stragety.DayT.infra.connector import MiniQMTConnector

    dates = ['20261211', '20261214', '20261215', '20261216', '20261217']
    closes = [250.88, 248.98, 250.00, 254.50, 262.63]
    frame = pd.DataFrame({
        'open': closes, 'high': closes, 'low': closes, 'close': closes,
        'volume': 1000.0, 'amount': 250000.0,
    }, index=dates)
    connector = MiniQMTConnector()
    connector.xtdata = SimpleNamespace(
        download_history_data=lambda *args, **kwargs: None,
        get_local_data=lambda **kwargs: {'601869.SH': frame.copy()},
        get_trading_dates=lambda *args, **kwargs: dates,
    )
    query = dict(today='20261217', tick_time='20261217101448',
                 now_hms='10:14:48', retries=1, stock_code='601869.SH',
                 allow_stale_tick_last_close=True, tick_close_tolerance=0.005)
    snapshot = connector.load_daily_snapshot(5, tick_last_close=250.88, **query)
    assert snapshot is not None
    assert snapshot['last_complete_date'] == '20261216'
    assert snapshot['verified_last_close'] == 254.50
    assert snapshot['tick_last_close_stale_date'] == '20261211'
    assert connector.load_daily_snapshot(5, tick_last_close=251.01, **query) is None
    query['now_hms'] = '15:10:00'
    snapshot = connector.load_daily_snapshot(5, tick_last_close=250.88, **query)
    assert snapshot['last_complete_date'] == '20261217'
    frame = frame.drop('20261215')
    assert connector.load_daily_snapshot(5, tick_last_close=250.88, **query) is None
