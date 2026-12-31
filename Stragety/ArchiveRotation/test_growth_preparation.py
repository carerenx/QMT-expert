import json
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pandas as pd
import pytest

from Stragety.ArchiveRotation.execution import execution_quote, order_quantity
from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES
from Stragety.ArchiveRotation.supplement_minutes import reduce_day
from Stragety.ArchiveRotation.supplement_growth_minutes import build_year


@pytest.mark.parametrize('code,day,allowed', [('sz300001', 20200821, False), ('sz300001', 20200824, True),
                                          ('sh688001', 20210510, True), ('sh600001', 20210510, False)])
def test_st_exit_limits_follow_board_and_chinext_change_date(code, day, allowed):
    bar = SimpleNamespace(code=code, risk_warning=1, open_932=8.5, high_931=8.6,
                          volume_931=1000, volume_932=1000)
    assert (execution_quote(bar, 10., True, 10, False, day) is not None) == allowed
    assert execution_quote(bar, 10., True, 10, True, day) is None


def raw(day, code):
    return pd.DataFrame(dict(code=code, trade_time=[f'{str(day)[:4]}-{str(day)[4:6]}-{str(day)[6:]} '
                                                  f'{minute // 100:02}:{minute % 100:02}:00' for minute in REGULAR_MINUTES],
                              open=10., high=10., low=10., close=10., vol=1000., amount=10000.))


def test_board_selector_preserves_main_default_and_star_lot_rules():
    data = pd.concat([raw(20200102, '600000.SH'), raw(20200102, '688001.SH')], ignore_index=True)
    default, _, _ = reduce_day(data, 20200102, set())
    explicit, _, _ = reduce_day(data, 20200102, set(), board='main')
    pd.testing.assert_frame_equal(default, explicit)
    growth, _, _ = reduce_day(data, 20200102, set(), board='growth')
    assert default.code.tolist() == ['sh600000']
    assert growth.code.tolist() == ['sh688001']
    assert order_quantity('sh688001', 199, False) == 0
    assert order_quantity('sh688001', 201, False) == 201
    assert order_quantity('sh688001', 199, True, 199) == 199


def test_partial_year_fill_keeps_old_row_and_supplies_all_marks_for_affected_code(tmp_path):
    primary = tmp_path / 'growth_minutes_2020'
    reference = tmp_path / 'growth_reference_2020'
    output = tmp_path / 'growth_completed_2020'
    original = tmp_path / 'original'
    for directory in (primary, reference, output, original):
        directory.mkdir()
    first = raw(20200102, '300001.SZ')
    base, _, _ = reduce_day(first, 20200102, set(), board='growth')
    base.to_parquet(primary / '2020.parquet', index=False)
    (primary / '2020.json').write_text(json.dumps(dict(year=2020, source=str(original))))
    text = first.assign(day=20200102, minute=REGULAR_MINUTES, volume=10.)
    text[['code', 'day', 'minute', 'open', 'high', 'low', 'close', 'volume']].to_csv(
        original / 'sz300001_2020.txt', index=False)
    pd.DataFrame(dict(day=[20200102, 20200103], code='sz300001', trading=1, risk_warning=0,
                      daily_ref_close=10., daily_ref_shares=240000.)).to_parquet(reference / '2020.parquet', index=False)
    buffer = BytesIO()
    raw(20200103, '300001.SZ').to_parquet(buffer, index=False)
    with ZipFile(tmp_path / '2020.zip', 'w') as bundle:
        bundle.writestr('20200103.parquet', buffer.getvalue())
    build_year(tmp_path, tmp_path, 2020)
    combined = pd.read_parquet(output / '2020.parquet')
    pd.testing.assert_frame_equal(combined.loc[combined.day.eq(20200102)].reset_index(drop=True), base)
    assert combined.day.tolist() == [20200102, 20200103]
    marks = pd.read_parquet(output / '2020.marks.parquet')
    assert set(marks.day) == {20200102, 20200103}
    assert all(len(values) == 240 for values in marks.closes)
    assert json.loads((output / '2020.json').read_text())['missing_after'] == []
