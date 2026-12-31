"""Offline tests for ETF sizing, causal selection and verified halt bounds."""
from types import SimpleNamespace

import pandas as pd

from Stragety.RedisQMT.CrossAssetRotation import ETFRotation_v1_WeeklyTrend as policy
from Stragety.RedisQMT.CrossAssetRotation.core.halts import halted,regular_labels


def test_indicator_series_is_causal():
    close=pd.Series(range(100,180),dtype=float)
    frame=pd.DataFrame(dict(close=close,amount=1e8))
    expected=policy.features(frame.iloc[:60])
    frame.loc[60:,'close']*=2
    pd.testing.assert_frame_equal(expected,policy.features(frame).iloc[:60])


def test_hysteresis_keeps_eligible_incumbent_until_large_score_advantage():
    rows={'a':SimpleNamespace(eligible=True,score=4.),'b':SimpleNamespace(eligible=True,score=4.9)}
    assert policy.choose(rows,'a')=='a'
    rows['b'].score=5.1
    assert policy.choose(rows,'a')=='b'


def test_small_capital_does_not_exceed_cash_risk_or_lot_size():
    shares=policy.quantity(2500.,2500.,2.)
    assert shares==900
    assert shares*2*.04<=2500*.03
    assert shares*2+5<=2500


def test_known_halt_does_not_authorize_any_other_missing_bars():
    assert len(regular_labels('513100.SH','20260409'))==180
    assert halted('513100.SH','20260409103000')
    assert not halted('513100.SH','20260409103100')
    assert len(regular_labels('513100.SH','20260410'))==240
    assert len(regular_labels('513500.SH','20260409'))==240


def test_capital_reference_does_not_modify_the_original_replay():
    from Stragety.RedisQMT.CrossAssetRotation.research.small_capital_reference import capitalized_replay
    from Stragety.RedisQMT.A144.research import replay_frozen_window as original
    import inspect
    source=inspect.getsource(original.replay)
    scaled=capitalized_replay()
    assert scaled.__kwdefaults__['capital']==2500.
    assert inspect.getsource(original.replay)==source
    assert '90000' in source


def test_tactical_policy_is_an_independent_source_with_no_old_strategy_import():
    import ast
    from pathlib import Path
    from Stragety.RedisQMT.CrossAssetRotation import ETFTactical_v2_MacroRepair as tactical
    assert tactical.STRATEGY=='ETFTACTICALV2'
    tree=ast.parse(Path(tactical.__file__).read_text())
    assert not any(isinstance(node,ast.ImportFrom) and node.module and 'A144_v' in node.module for node in ast.walk(tree))
