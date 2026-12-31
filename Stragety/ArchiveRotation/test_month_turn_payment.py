import pytest

from Stragety.ArchiveRotation.diagnose_month_turn_payment import uncertain_cash_terms


def notice():
    return ['证券代码：002037 不送红股，不以资本公积转增股本。'
            '每10股派0.520000元人民币现金（含税）。'
            '股权登记日为：2021年7月21日，除权除息日为：2021年7月22日。'
            '现金红利将于2020年7月22日划入账户。']


def test_source_conflict_is_retained_without_inventing_payment_year():
    terms = uncertain_cash_terms(notice())
    assert terms['gross_cash_per_share'] == pytest.approx(.052)
    assert terms['record_day'] == 20210721
    assert terms['ex_day'] == 20210722
    assert terms['literal_cash_payment_day'] == 20200722
    assert 'cash_payment_day' not in terms


@pytest.mark.parametrize('before,after', [('002037', '002038'), ('0.520000', '0.620000'),
                                         ('2020年7月22日', '2021年7月22日')])
def test_changed_source_is_rejected_instead_of_reusing_case_assumptions(before, after):
    with pytest.raises(ValueError):
        uncertain_cash_terms([notice()[0].replace(before, after)])
