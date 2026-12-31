import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.ArchiveRotation_v20_LongReversal import signals


def fixture():
    days = pd.bdate_range('2020-01-01', periods=160).strftime('%Y%m%d').astype(int)
    rows = []
    for number in range(10):
        code = f'sh{600000 + number}'
        logs = np.full(len(days), [-.002, -.001, .001][min(number, 2)])
        logs[100:] = [.001, -.001, .002][min(number, 2)]
        closes = 10 * np.exp(logs.cumsum())
        references = closes / np.exp(logs)
        for day, close, reference in zip(days, closes, references):
            rows.append((day, code, close, reference, 0, 50_000 + number * 10_000,
                         10_000_000., 1))
    return pd.DataFrame(rows, columns=['day', 'code', 'close', 'execution_preclose',
                                       'risk_warning', 'turnover_proxy', 'float_value_proxy', 'trading'])


def test_long_reversal_skips_latest_month_and_requires_full_warmup():
    scores = signals(fixture())
    assert scores['reversal'].iloc[:119].isna().all().all()
    first = scores['reversal'].iloc[119].dropna()
    assert first.index.tolist() == ['sh600000', 'sh600001', 'sh600002']
    assert first['sh600000'] == pytest.approx(.2)
    assert first['sh600001'] == pytest.approx(.1)
    assert first['sh600002'] == pytest.approx(-.1)
    assert pd.isna(scores['recovered'].iloc[119]['sh600001'])
    assert scores['recovered'].iloc[119]['sh600000'] == pytest.approx(.2)


def test_long_reversal_future_prices_do_not_change_prior_scores():
    panel = fixture()
    cut = sorted(panel.day.unique())[140]
    original = signals(panel)
    panel.loc[panel.day.ge(cut), 'close'] *= 2
    modified = signals(panel)
    for name in original:
        pd.testing.assert_frame_equal(original[name].loc[lambda frame: frame.index < cut],
                                      modified[name].loc[lambda frame: frame.index < cut])


def test_long_reversal_rejects_old_data_and_excludes_risk_warning():
    panel = fixture()
    panel.loc[panel.code.eq('sh600000'), 'risk_warning'] = 1
    assert signals(panel)['reversal']['sh600000'].isna().all()
    panel.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError):
        signals(panel)
