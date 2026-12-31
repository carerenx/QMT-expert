import importlib.util
from pathlib import Path

import pytest


def test_reverse_leg_and_cash_reserve_survive_zero_holdings_and_missed_daily_init(monkeypatch):
    path = Path(__file__).resolve().parents[1] / (
        'Stragety/MiniQMT_Stragety/DayT/DayT_v0629_CarryBuybackDayT.py')
    spec = importlib.util.spec_from_file_location('dayt_carry_buyback_test', path)
    strategy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(strategy)
    monkeypatch.setattr(strategy, '_log', lambda message: None)
    portfolio = strategy.PortfolioRunner(dry_run=True)
    runner = strategy.StrategyRunner(portfolio, '601869.SH')
    other = '600000.SH'
    portfolio.runners[runner.stock_qmt] = runner
    runner._init_state()
    runner.execution_book.record('sell', 'REV-T sell', -100, 219.02)
    runner.st.update(trade_date='20260324', fstate=strategy.STATE_SOLD, base_shares=0,
                     short_legs=[(219.02, 100)], sell_fill_price=219.02, buyback_target=216.96,
                     buyback_tightened=True)

    runner._reset_previous_day('20260325')
    runner._reset_previous_day('20260326')

    assert strategy.SEED_SELECTION_ENABLED is False
    assert runner.has_open_legs()
    assert runner._carried_reverse['legs'] == [(219.02, 100)]
    assert runner._carried_reverse['prices']['buyback_target'] == 216.96
    assert portfolio.reserved_cash(other) == pytest.approx(219.02 * 100 * 1.01)
    assert portfolio.reserved_cash(runner.stock_qmt) == 0
