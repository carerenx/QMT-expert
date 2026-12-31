import pytest

from Stragety.ArchiveRotation.parse_distribution_candidates import standard_candidate
from Stragety.ArchiveRotation.verify_distribution_notices import named_cash_terms, published_reference_cash


def test_unpunctuated_named_dates_are_explicit_and_amounts_are_not_tax_net():
    notice = dict(code='000605', announcement_date='2020-06-10', file='example.pdf', url='source', sha256='hash')
    text = ('证券代码：000605 二、权益分派方案每10股派0.2元人民币现金（含税；扣税后每10股派0.18元）'
            '三、股权登记日与除权除息日本次权益分派股权登记日为2020年6月15日，除权除息日为2020年6月16日。'
            '现金红利将于2020年6月16日划入资金账户。')
    event = standard_candidate(notice, [text])
    assert event['gross_cash_per_share'] == .02
    assert event['record_day'] == 20200615
    assert event['ex_day'] == event['cash_payment_day'] == 20200616
    with pytest.raises(ValueError):
        standard_candidate(notice, [text.replace('现金红利将于', '办理手续日期为')])


def test_cash_dividend_wording_requires_current_scheme_and_unambiguous_amount():
    text = '二、权益分派方案向全体股东每10股派发现金股利0.80元人民币(含税；扣税后每10股派0.72元)。三、相关日期'
    assert named_cash_terms(text) == .08
    with pytest.raises(ValueError):
        named_cash_terms(text.replace('权益分派方案', '董事会建议'))
    with pytest.raises(ValueError):
        named_cash_terms(text.replace('三、', '每10股派发现金股利0.90元人民币(含税)。三、'))


def test_explicit_prior_session_reference_does_not_become_actual_cash():
    text = '每股现金红利0.30元。除权参考价格=（前一交易日收盘价格-0.2996）元/股'
    assert published_reference_cash(text) == .2996
    assert published_reference_cash('每股现金红利0.30元') is None
    with pytest.raises(ValueError, match='ambiguous'):
        published_reference_cash(text + '另一公式前收盘价格-0.4')


def test_literal_payment_year_before_record_date_is_not_silently_corrected():
    notice = dict(code='002037', announcement_date='2021-07-14', file='example.pdf', url='source', sha256='hash')
    text = ('证券代码：002037 二、分红派息方案每10股派0.520000元人民币现金（含税）'
            '三、股权登记日为：2021年7月21日，除权除息日为：2021年7月22日。'
            'A股股东现金红利将于2020年7月22日划入资金账户。')
    with pytest.raises(ValueError, match='outside the supported timeline'):
        standard_candidate(notice, [text])
