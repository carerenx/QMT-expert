from types import SimpleNamespace
import json

import pymupdf
import pytest

from Stragety.ArchiveRotation.collect_first_repurchase_notices import collect, qualifies, query_periods
from Stragety.ArchiveRotation.inspect_first_repurchase_notices import execution_terms


def test_titles_cover_first_execution_variants_and_exclude_different_assets_or_cancellation():
    for title in ('关于首次回购公司股份的公告', '关于首次实施回购部分A股社会公众股份的公告',
                  '关于首次以集中竞价交易方式回购股份暨回购进展的公告',
                  '关于首次回购公司股份公告的更正公告'):
        assert qualifies('000338', title)
    for code, title in [('300001', '关于首次回购公司股份的公告'), ('688001', '关于首次回购公司股份的公告'),
                        ('000338', '关于首次回购H股股份的公告'), ('000338', '关于首次回购B股股份的公告'),
                        ('000338', '关于首次回购注销限制性股票的公告'), ('000338', '首次回购方案的公告')]:
        assert not qualifies(code, title)
    assert query_periods()[0] == ('2021-01-01', '2021-01-31')
    assert query_periods()[-1] == ('2022-12-01', '2022-12-31')
    assert len(query_periods()) == 24


def test_archived_scope_and_known_primary_references_without_network(monkeypatch, tmp_path):
    calls = []
    known = {'2022-05': ('000338', '2022-05-25', '1213481606'),
             '2022-03': ('002352', '2022-03-04', '1212503087'),
             '2022-09': ('002414', '2022-09-21', '1214635737')}
    def post(url, data, **kwargs):
        calls.append(data)
        rows = []
        if data['plate'] == 'sz' and data['seDate'][:7] in known:
            code, day, identifier = known[data['seDate'][:7]]
            rows.append(dict(secCode=code, announcementTitle='关于首次回购公司股份的公告',
                             adjunctUrl=f'finalpage/{day}/{identifier}.PDF', announcementTime=0))
        value = dict(totalAnnouncement=len(rows), announcements=rows)
        return SimpleNamespace(content=json.dumps(value).encode(), json=lambda: value, raise_for_status=lambda: None)
    with pymupdf.open() as document:
        document.new_page().insert_text((30, 30), 'test fixture, not actual repurchase evidence')
        raw = document.tobytes()
    monkeypatch.setattr('Stragety.ArchiveRotation.collect_first_repurchase_notices.requests.post', post)
    monkeypatch.setattr('Stragety.ArchiveRotation.collect_first_repurchase_notices.requests.get',
                        lambda *args, **kwargs: SimpleNamespace(content=raw, raise_for_status=lambda: None))
    output = tmp_path / 'collection'
    collect(output)
    value = json.loads((output / 'collection_manifest.json').read_text(encoding='utf-8'))
    assert len(calls) == len(value['completed_queries']) == 48
    assert len(value['notices']) == 3 and value['known_reference_missing'] == []
    assert value['coverage_complete'] is False
    assert value['status'] == 'requested_query_pages_and_selected_downloads_complete'
    assert all('2021-01-01' <= call['seDate'][:10] <= call['seDate'][-10:] <= '2022-12-31' for call in calls)
    assert all('category' not in call for call in calls)
    with pytest.raises(ValueError, match='preserve'):
        collect(output)


def test_out_of_scope_selected_publication_stops_and_preserves_incomplete_manifest(monkeypatch, tmp_path):
    value = dict(totalAnnouncement=1, announcements=[dict(secCode='600000',
                 announcementTitle='关于首次回购股份的公告', adjunctUrl='finalpage/2020-12-31/123456.PDF')])
    monkeypatch.setattr('Stragety.ArchiveRotation.collect_first_repurchase_notices.requests.post',
        lambda *args, **kwargs: SimpleNamespace(content=json.dumps(value).encode(), json=lambda: value,
                                               raise_for_status=lambda: None))
    output = tmp_path / 'bad'
    with pytest.raises(ValueError, match='monthly scope'):
        collect(output)
    manifest = json.loads((output / 'collection_manifest.json').read_text(encoding='utf-8'))
    assert manifest['status'] == 'incomplete' and manifest['notices'] == []
    assert len(list(output.glob('*_query_1.json'))) == 1


def test_execution_terms_use_completed_sentence_not_board_authorisation_amount():
    plan = '2022年3月2日，董事会审议通过回购方案，拟回购金额不超过20亿元。'
    actual = ('2022年3月3日，公司首次通过股份回购专用账户以集中竞价方式回购公司股份215,000股，'
              '最高成交价58.64元，最低成交价58.48元，成交总金额为12,583,347.89元（不含交易费用）。')
    terms = execution_terms([plan + actual])
    assert terms['actual_execution_day'] == 20220303
    assert terms['executed_shares'] == 215000
    assert terms['executed_cash_yuan'] == '12583347.89'
    assert terms['share_cancellation_verified'] is False
    with pytest.raises(ValueError):
        execution_terms([plan])
    with pytest.raises(ValueError):
        execution_terms([actual + actual.replace('3月3日', '3月4日')])
    with pytest.raises(ValueError):
        execution_terms(['截至' + actual])
    with pytest.raises(ValueError):
        execution_terms(['公司将于' + actual])


def test_execution_variants_cash_units_and_asset_ambiguity():
    actual = ('公司于2022年5月24日首次通过集中竞价方式回购公司A股股份，回购股份数量为3,600股，'
              '支付的总金额为人民币4.2万元（不含交易费用）。')
    assert execution_terms([actual])['executed_cash_yuan'] == '42000.0'
    bad = actual.replace('股份数量为3,600股', '股份数量为0股')
    with pytest.raises(ValueError):
        execution_terms([bad])
    with pytest.raises(ValueError):
        execution_terms(['H股' + actual.replace('A股', '')])
    with pytest.raises(ValueError, match='20200101'):
        execution_terms([actual.replace('2022年', '2019年')])


def test_completed_cash_labels_and_repeated_identical_date_do_not_read_plan_amounts():
    base = ('2021年1月26日，公司首次回购股份数量为1,550,000股，占公司截止2021年1月26日总股本0.09%，'
            '已支付的资金总额为人民币2,538.34万元（不含交易费用）。')
    assert execution_terms([base])['executed_cash_yuan'] == '25383400.00'
    for label in ('交易总金额', '成交金额'):
        changed = base.replace('支付的资金总额', label)
        assert execution_terms([changed])['executed_shares'] == 1550000
