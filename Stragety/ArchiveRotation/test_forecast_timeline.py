from datetime import datetime, timedelta, timezone

import pytest

from Stragety.ArchiveRotation.forecast_timeline import disclosure_groups, latest_ready_group


def notice(day, name, revision=False):
    return dict(code='000001', file=name, publication_date=day, is_revision=revision,
                publication_timestamp=int(datetime.fromisoformat(day).replace(
                    tzinfo=timezone(timedelta(hours=8))).timestamp() * 1000))


CALENDAR = [20210408, 20210409, 20210412, 20210413, 20210414, 20210415, 20210416, 20210419]


def test_publication_date_is_followed_by_a_complete_later_session_and_then_a_ready_morning():
    groups = disclosure_groups([notice('2021-04-09', 'original')], CALENDAR)
    assert groups[0]['decision_day'] == 20210412
    assert groups[0]['ready_day'] == 20210413
    assert latest_ready_group(groups, '000001', 20210412) is None
    assert latest_ready_group(groups, '000001', 20210413)['source_files'] == ['original']
    weekend = disclosure_groups([notice('2021-04-11', 'weekend')], CALENDAR)
    assert weekend[0]['ready_day'] == 20210413


def test_adverse_future_update_cannot_change_earlier_readiness_or_get_a_faster_delay():
    initial = [notice('2021-04-09', 'original')]
    before = disclosure_groups(initial, CALENDAR)
    after = disclosure_groups(initial + [notice('2021-04-13', 'bad_revision', True)], CALENDAR)
    assert before[0] == after[0]
    assert latest_ready_group(after, '000001', 20210414)['source_files'] == ['original']
    assert latest_ready_group(after, '000001', 20210415)['source_files'] == ['bad_revision']


def test_same_day_versions_and_orphan_revision_stay_visible_instead_of_falling_back():
    records = [notice('2021-04-09', 'original'), notice('2021-04-13', 'version1', True),
               notice('2021-04-13', 'version2', True)]
    groups = disclosure_groups(records, CALENDAR)
    latest = latest_ready_group(groups, '000001', 20210415)
    assert latest['same_day_ambiguous'] is True
    assert latest['source_files'] == ['version1', 'version2']
    orphan = disclosure_groups([notice('2021-04-09', 'orphan', True)], CALENDAR)
    assert orphan[0]['revision_without_observed_original'] is True


def test_invalid_calendar_old_dates_and_missing_publication_evidence_are_rejected():
    with pytest.raises(ValueError, match='20200101'):
        disclosure_groups([notice('2019-12-31', 'old')], CALENDAR)
    with pytest.raises(ValueError, match='ordered unique'):
        disclosure_groups([], [20210409, 20210409])
    record = notice('2021-04-09', 'missing')
    record['publication_timestamp'] = None
    with pytest.raises(ValueError, match='date bucket'):
        disclosure_groups([record], CALENDAR)


def test_financial_period_confirmed_by_later_correction_cannot_be_backdated_to_original():
    record = notice('2021-03-30', 'wrong_title_original')
    record['information_date'] = '2021-03-31'
    calendar = [20210330, 20210331, 20210401, 20210402, 20210406]
    groups = disclosure_groups([record], calendar)
    assert groups[0]['publication_day'] == 20210330
    assert groups[0]['information_day'] == 20210331
    assert latest_ready_group(groups, '000001', 20210401) is None
    assert latest_ready_group(groups, '000001', 20210402)['source_files'] == ['wrong_title_original']
    record['information_date'] = '2021-03-29'
    with pytest.raises(ValueError, match='cannot predate'):
        disclosure_groups([record], calendar)
