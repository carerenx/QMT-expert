from datetime import date, timedelta

import pytest

from Stragety.ArchiveRotation.collect_earnings_forecast_chain import collect, qualifies, query_periods


def test_forecast_chain_months_cover_only_permitted_dates_without_overlap_or_gaps():
    periods = query_periods()
    assert len(periods) == 17
    assert periods[0][0] == '2020-01-01'
    assert periods[-1][1] == '2021-05-15'
    assert periods[1] == ('2020-02-01', '2020-02-29')
    for previous, following in zip(periods, periods[1:]):
        assert date.fromisoformat(previous[1]) + timedelta(days=1) == date.fromisoformat(following[0])


@pytest.mark.parametrize('title,expected', [('2021年第一季度业绩预告更正公告', True),
                                         ('2021年一季度业绩预减公告', True),
                                         ('2021年度第一季度业绩预亏公告', True),
                                         ('2021年第一季度业绩快报', False),
                                         ('2020年第一季度业绩预增公告', False)])
def test_forecast_chain_keeps_adverse_updates_without_mixing_financial_periods(title, expected):
    assert qualifies('600001', title) is expected
    assert qualifies('300001', title) is False


def test_forecast_chain_cannot_overwrite_a_previous_collection_snapshot(tmp_path):
    manifest = tmp_path / 'collection_manifest.json'
    manifest.write_text('previous source snapshot', encoding='utf-8')
    with pytest.raises(ValueError, match='fresh output'):
        collect(tmp_path, [])
    assert manifest.read_text(encoding='utf-8') == 'previous source snapshot'
