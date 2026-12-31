import sys

import pytest

from Stragety.ArchiveRotation import ArchiveRotation_v18_LiquidityRegime as strategy


@pytest.mark.parametrize('extra', [[], ['--rule', 'cohort_drawdown10']])
@pytest.mark.parametrize('stage', ['forward2026', 'continuous2026'])
def test_forward_requires_a_frozen_candidate_before_reading_any_data(monkeypatch, extra, stage):
    monkeypatch.setattr(sys, 'argv', ['strategy', '--cache', 'unused', '--daily-reference', 'unused',
                                     '--output', 'unused', '--stage', stage, *extra])
    monkeypatch.setattr(strategy, 'load_panel', lambda *args: pytest.fail('data read before rule guard'))
    with pytest.raises(SystemExit) as error:
        strategy.main()
    assert error.value.code == 2
