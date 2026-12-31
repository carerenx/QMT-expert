import json
from types import SimpleNamespace

import pytest

from Stragety.ArchiveRotation.collect_distribution_notices import collect, implementation_title
from Stragety.ArchiveRotation.parse_distribution_candidates import standard_candidate
from Stragety.ArchiveRotation.verify_distribution_notices import named_cash_terms, normalized_notice_text, verify_terms


@pytest.mark.parametrize('code,plate', [('600000', 'sh'), ('000001', 'sz'), ('688001', 'sh'),
                                      ('300001', 'sz'), ('301001', 'sz')])
def test_exchange_and_date_scope_are_explicit_without_network(monkeypatch, tmp_path, code, plate):
    calls = []
    def post(url, data, **kwargs):
        calls.append(data)
        value = ([dict(code=code, orgId='fixture')] if 'topSearch' in url
                 else dict(totalAnnouncement=0, announcements=[]))
        return SimpleNamespace(content=json.dumps(value).encode(), json=lambda: value, raise_for_status=lambda: None)
    monkeypatch.setattr('Stragety.ArchiveRotation.collect_distribution_notices.requests.post', post)
    collect(code, tmp_path, end_date='2022-12-31')
    assert calls[1]['plate'] == plate
    assert calls[1]['column'] == ('sse' if plate == 'sh' else 'szse')
    assert calls[1]['seDate'] == '2020-01-01~2022-12-31'
    assert json.loads((tmp_path / f'{code}_query_scope.json').read_text())['end'] == '2022-12-31'


def test_growth_notice_codes_use_correct_exchange_and_cash_dates():
    notice = dict(code='688001', announcement_date='2021-05-20', url='test', file='test.pdf', sha256='test')
    pages = ['证券代码：688001 每股分配比例 A股每股现金红利人民币0.1元 '
             '股权登记日 现金红利发放 2021/6/1 2021/6/2 2021/6/2 无送转方案']
    assert standard_candidate(notice, pages)['code'] == 'sh688001'
    notice['code'] = '300001'
    pages = ['证券代码：300001 每10股派1元人民币现金(含税)。不转增股本。股权登记日：2021年6月1日 '
             '除权除息日：2021年6月2日 现金红利将于2021年6月2日发放。']
    event = standard_candidate(notice, pages)
    assert event['code'] == 'sz300001'
    assert event['gross_cash_per_share'] == .1
    assert event['ex_day'] == event['cash_payment_day'] == 20210602


def test_implementation_of_equity_titles_do_not_admit_bond_redemptions():
    assert implementation_title('关于2019年度权益分派实施的公告')
    assert implementation_title('2021年度利润分配实施公告')
    assert not implementation_title('关于实施权益分派期间暂停转股的公告')
    assert not implementation_title('关于可转债赎回实施的第十次提示性公告')


def test_star_plain_per_share_cash_requires_simple_explicit_table():
    notice = dict(code='688156', announcement_date='2021-05-20', url='test', file='test.pdf', sha256='test')
    template = ('证券代码：688156 是否涉及差异化分红送转：否 每股分配比例 每股现金红利0.20元 '
                '股权登记日 除权（息）日 现金红利发放日 2021/5/31 2021/6/1 2021/6/1')
    event = standard_candidate(notice, [template])
    assert event['source_format'] == 'star_per_share'
    assert event['gross_cash_per_share'] == .20
    for changed in (template.replace('送转：否', '送转：是'), template + ' 每股现金红利0.18元',
                    template + ' B股每股现金红利0.20元'):
        with pytest.raises(ValueError):
            standard_candidate(notice, [changed])


def test_star_transfer_without_shares_suffix_keeps_separate_listing_date():
    notice = dict(code='688210', announcement_date='2022-06-07', url='test', file='test.pdf', sha256='test')
    pages = ['证券代码：688210 是否涉及差异化分红送转：否 每股分配比例 每股现金红利0.2元 每股转增0.4股 '
             '股权登记日 除权（息）日 新增无限售条件流通股份上市日 现金红利发放日 '
             '2022/6/13 2022/6/14 2022/6/15 2022/6/14']
    event = standard_candidate(notice, pages)
    assert event['capital_transfer_per_share'] == .4
    assert event['share_listing_day'] == 20220615
    assert event['cash_payment_day'] == 20220614


def test_cash_paid_wording_is_limited_to_current_implementation_section():
    full = '一、预案每10股派发2元人民币现金(含税)二、权益分派方案每10股派发1元人民币现金(含税)三、登记日'
    assert named_cash_terms(full) == .1
    with pytest.raises(ValueError):
        named_cash_terms(full.split('二、')[0])


def test_cash_without_currency_label_uses_current_scheme_not_old_proposal():
    text = ('一、审议方案每10股派发现金0.2元(含税)'
            '二、本次实施的利润分配及资本公积金转增股本方案每10股派发现金0.1元(含税)三、日期')
    assert named_cash_terms(text) == .01
    assert named_cash_terms(text.replace('派发现金0.1元', '派3.00元现金')) == .3
    with pytest.raises(ValueError):
        named_cash_terms(text.split('二、')[0])


def test_exact_footer_restores_split_payment_year_without_skipping_arbitrary_text():
    footer = '本公司及董事会全体成员保证信息披露的内容真实、准确、完整，没有虚假记载、误导性陈述或重大遗漏。'
    assert normalized_notice_text(['现金红利将于2021\n' + footer, '年5月21日']) == '现金红利将于2021年5月21日'
    other = '现金红利将于2021另行通知年5月21日'
    assert normalized_notice_text([other]) == other


def test_parenthesized_ex_date_preserves_explicit_named_payment():
    notice = dict(code='300501', announcement_date='2020-05-22', url='test', file='test.pdf', sha256='test')
    pages = ['证券代码：300501 每10股派0.50元人民币现金（含税）'
             '股权登记日：2020年5月28日 除权日（除息日）：2020年5月29日 '
             '现金红利将于2020年5月29日']
    event = standard_candidate(notice, pages)
    assert event['gross_cash_per_share'] == .05
    assert event['ex_day'] == event['cash_payment_day'] == 20200529


def test_reviewed_reference_cash_keeps_actual_payment_separate_and_rejects_stock_rights():
    event = dict(code='sz300611', source_format='sz_cash_reference', record_day=20200707,
                 ex_day=20200708, cash_payment_day=20200708, share_listing_day=None,
                 gross_cash_per_share=.05, reference_cash_per_share=.048463,
                 capital_transfer_per_share=0)
    text = ('证券代码：300611 本次权益分派实施后，公司总股本保持不变 '
            '每10股派0.500000元人民币现金（含税）除权除息价格=股权登记日收盘价-0.048463元/股 '
            '股权登记日为：2020年7月7日 除权除息日为：2020年7月8日 现金红利将于2020年7月8日')
    verify_terms(event, [text])
    for changed in (dict(event, gross_cash_per_share=.048463), dict(event, reference_cash_per_share=.05)):
        with pytest.raises(ValueError):
            verify_terms(changed, [text])
    with pytest.raises(ValueError, match='unchanged'):
        verify_terms(event, [text + '每10股转增4股'])


def test_reviewed_transfer_uses_current_gross_terms_and_explicit_listing():
    event = dict(code='sz300756', source_format='sz_transfer_named', record_day=20200615,
                 ex_day=20200616, share_listing_day=20200616, cash_payment_day=20200616,
                 gross_cash_per_share=.32, capital_transfer_per_share=.4)
    text = ('证券代码：300756 二、权益分派方案 每10股派发现金红利3.20元（含税）每10股转增4股 '
            '三、股权登记日为：2020年6月15日 除权除息日为：2020年6月16日 '
            '无限售条件流通股的起始交易日为2020年6月16日 现金红利将于2020年6月16日')
    verify_terms(event, [text])
    with pytest.raises(ValueError):
        verify_terms(dict(event, share_listing_day=20200617), [text])
    with pytest.raises(ValueError):
        verify_terms(event, [text.replace('起始交易日为2020年6月16日', '起始交易日另行公告')])
