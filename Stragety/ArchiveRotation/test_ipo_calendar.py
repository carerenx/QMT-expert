from types import SimpleNamespace

import pytest

from Stragety.ArchiveRotation.prepare_sse_ipo_calendar import extract_tables


def page(header, body):
    return SimpleNamespace(rect=SimpleNamespace(width=600),
                           get_text=lambda clip=None: header if clip else header + '\n' + body)


def test_IPO_identity_is_separate_from_new_listing_reason_and_offer_date():
    ipo = page('股票年度首次发行', '证券代码\n600001\n新公司\n2019. 12. 30')
    listing = page('上市公司股份变动',
                   '600001\n新公司\n10.00\nA 股新上市\n2020. 02. 03\n'
                   '600002\n重新上市公司\n20.00\nA 股新上市\n2020. 06. 08\n')
    rows, report = extract_tables([ipo, listing], 2020)
    assert rows == [dict(code='sh600001', name='新公司', ipo_source_page=1,
                         listing_day=20200203, listing_source_page=2)]
    assert report['excluded_new_listings'][0]['code'] == 'sh600002'
    assert report['annual_ipo_codes'] == 1
    assert report['new_A_listing_codes'] == 2


def test_missing_listing_dates_and_duplicate_identity_are_rejected():
    ipo = page('股票年度首次发行', '证券代码\n600001\n新公司')
    with pytest.raises(ValueError, match='incomplete'):
        extract_tables([ipo], 2020)
    with pytest.raises(ValueError, match='duplicate annual IPO'):
        extract_tables([ipo, ipo], 2020)


def test_out_of_scope_listing_or_metadata_year_is_rejected():
    ipo = page('股票年度首次发行', '证券代码\n600001\n新公司')
    listing = page('上市公司股份变动', '600001\n新公司\n10.00\nA 股新上市\n2019. 12. 30\n')
    with pytest.raises(ValueError, match='outside declared'):
        extract_tables([ipo, listing], 2020)
    with pytest.raises(ValueError, match='only2020'):
        extract_tables([], 2019)
