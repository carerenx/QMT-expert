import importlib.util
from pathlib import Path
import pytest


@pytest.fixture(scope='module')
def strategy():
    path = Path(__file__).resolve().parents[1] / (
        'Stragety/MiniQMT_Stragety/DayT/DayT_v0630_StrongTrendCoreDayT.py')
    spec = importlib.util.spec_from_file_location('dayt_strong_trend_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('strong,shares,sellable,expected', [
    (True, 100, 100, 0),
    (True, 200, 200, 100),
    (True, 200, 100, 100),
    (True, 150, 150, 0),
    (False, 100, 100, 100),
])
def test_reverse_entry_respects_strong_trend_core_lot(strategy, strong, shares, sellable, expected):
    runner = strategy.StrategyRunner(strategy.PortfolioRunner(dry_run=True), '601869.SH')
    runner.st.update(strong_trend=strong, base_shares=shares, rev_t_sell_fills=2)
    runner._paired_long_capacity = lambda price: {'pairing_shares': sellable}
    assert runner._new_t_shares(219.02, 'SELL') == expected
