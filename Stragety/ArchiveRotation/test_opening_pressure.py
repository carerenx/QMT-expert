import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.diagnose_opening_pressure import opening_pressure, selections


def fixture():
    rows = []
    for day in pd.bdate_range('2020-01-01', periods=70):
        for number in range(10):
            row = dict(day=int(day.strftime('%Y%m%d')), code=f'sh600{number:03}', close=10.,
                       trading=1, risk_warning=0, turnover_proxy=60_000 + number * 10_000,
                       float_value_proxy=1_000_000.)
            for minute in range(931, 941):
                row[f'open_{minute}'] = 10 + (minute - 931) * (.01 if number % 2 else -.01)
                row[f'volume_{minute}'] = 100.
            rows.append(row)
    return pd.DataFrame(rows)


def test_pressure_uses_directional_minute_volume_and_is_unit_invariant():
    frame = fixture().iloc[:2].copy()
    assert opening_pressure(frame).tolist() == [-1., 1.]
    # Two rising minutes with volumes3 and1, one falling minute with volume2.
    for minute in range(931, 941):
        frame.loc[0, f'open_{minute}'] = 10.
        frame.loc[0, f'volume_{minute}'] = 0.
    for minute, price, volume in [(931, 10., 3.), (932, 11., 2.), (933, 10., 1.), (934, 11., 0.)]:
        frame.loc[0, f'open_{minute}'] = price
        frame.loc[0, f'volume_{minute}'] = volume
    assert opening_pressure(frame).iloc[0] == pytest.approx(1 / 3)
    changed = frame.copy()
    for minute in range(931, 941):
        changed[f'open_{minute}'] *= 3
        changed[f'volume_{minute}'] *= 100
    np.testing.assert_allclose(opening_pressure(frame), opening_pressure(changed))
    frame.loc[0, 'volume_931'] = -1
    frame.loc[1, 'open_939'] = np.nan
    assert opening_pressure(frame).isna().all()


def test_masks_have_no_future_dependence_and_share_identical_pool_requirements():
    frame = fixture()
    original, _ = selections(frame)
    changed = frame.copy()
    cutoff = sorted(frame.day.unique())[64]
    changed.loc[changed.day.gt(cutoff), ['close', 'turnover_proxy', 'open_931']] = 999.
    after, _ = selections(changed)
    for name in original:
        pd.testing.assert_frame_equal(original[name].loc[:cutoff], after[name].loc[:cutoff])
    control = original['low_turnover_control']
    signal = original['opening_pressure_high']
    assert not control.iloc[:59].to_numpy().any()
    assert (signal & ~control).to_numpy().sum() == 0
    assert control.iloc[-1].sum() == 3
    assert signal.iloc[-1].sum() == 1
    assert signal.iloc[-1]['sh600001']


def test_pre_2020_input_is_rejected():
    frame = fixture()
    frame.loc[0, 'day'] = 20191231
    with pytest.raises(ValueError, match='20200101'):
        selections(frame)
