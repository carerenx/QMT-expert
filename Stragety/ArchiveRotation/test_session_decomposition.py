import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v21_SessionDecomposition import signals


def fixture():
    days = pd.bdate_range('2020-01-01', periods=80).strftime('%Y%m%d').astype(int)
    rows = []
    for number in range(10):
        gap = [-.01, .005, -.002][min(number, 2)]
        intraday = [.01, -.005, .001][min(number, 2)]
        reference = 10.
        for day in days:
            opening = reference * np.exp(gap)
            close = opening * np.exp(intraday)
            rows.append((day, f'sh{600000 + number}', opening, close, reference,
                         0, 50_000 + number * 10_000, 10_000_000., 1))
            reference = close
    return pd.DataFrame(rows, columns=['day', 'code', 'open', 'close', 'execution_preclose',
                                       'risk_warning', 'turnover_proxy', 'float_value_proxy', 'trading'])


def test_session_components_match_known_returns_and_full_warmup():
    scores = signals(fixture())
    assert scores['gap'].iloc[:59].isna().all().all()
    assert scores['gap'].iloc[59].dropna().index.tolist() == ['sh600000', 'sh600001', 'sh600002']
    assert scores['gap'].iloc[59]['sh600000'] == pytest.approx(.2)
    assert scores['intraday'].iloc[59]['sh600000'] == pytest.approx(.2)
    assert scores['gap'].iloc[59]['sh600002'] == pytest.approx(.04)
    assert scores['intraday'].iloc[59]['sh600002'] == pytest.approx(.02)


def test_session_ranking_does_not_treat_reference_unit_change_as_momentum():
    panel = fixture()
    original = signals(panel)
    cut = sorted(panel.day.unique())[50]
    panel.loc[panel.day.ge(cut), ['open', 'close', 'execution_preclose']] *= .5
    modified = signals(panel)
    for name in original:
        pd.testing.assert_frame_equal(original[name], modified[name])


def test_session_ranking_is_causal_and_rejects_pre_2020_inputs():
    panel = fixture()
    cut = sorted(panel.day.unique())[65]
    original = signals(panel)
    panel.loc[panel.day.ge(cut), 'open'] *= 1.1
    modified = signals(panel)
    for name in original:
        pd.testing.assert_frame_equal(original[name].loc[lambda frame: frame.index < cut],
                                      modified[name].loc[lambda frame: frame.index < cut])
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        signals(panel)
