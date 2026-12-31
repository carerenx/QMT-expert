from types import SimpleNamespace

import pytest

from Stragety.MiniQMT_Stragety.DayT import DayT_v0645_ATRRiskBudgetDayT as strategy


@pytest.mark.parametrize('held_atr,expected', [(1.0, 500), (2.5, 200), (3.0, 0), (None, 0)])
def test_portfolio_budget_counts_existing_positions(held_atr, expected, monkeypatch):
    runner = strategy.PortfolioRunner.__new__(strategy.PortfolioRunner)
    runner.seed = SimpleNamespace(state={'baseline_cash': 100_000.0})
    monkeypatch.setattr(runner, '_seed_held_atr', lambda code, today: held_atr)
    monkeypatch.setattr(strategy, '_log', lambda message: None)
    positions = [SimpleNamespace(stock_code='600519.SH', volume=1000)]

    assert runner._seed_risk_share_cap(2.0, positions, 65_000.0, 500.0, '20251201') == expected


def test_first_entry_uses_cash_net_of_reserved_cash():
    runner = strategy.PortfolioRunner.__new__(strategy.PortfolioRunner)
    runner.seed = SimpleNamespace(state={'baseline_cash': None})

    assert runner._seed_risk_share_cap(2.0, [], 100_000.0, 10_000.0, '20251201') == 400
