from decimal import Decimal

import pytest

from Stragety.ArchiveRotation.forecast_table_terms import attributable_table, money_range


def table(current='盈利：25,590.46万元–28,149.51万元', previous='盈利：12,795.23万元', growth='比上年同期上升：100%–120%'):
    return [['项目', '本报告期', '上年同期'], ['归属于上市公司\n股东的净利润', current, previous],
            [None, growth, ''], ['基本每股收益', '盈利：0.1896元/股–0.2085元/股', '盈利：0.0948元/股']]


def test_forecast_table_currency_units_and_growth_reconcile_without_using_eps():
    result = attributable_table(table())
    assert result['current_profit_low_yuan'] == '255904600'
    assert result['previous_profit_yuan'] == '127952300'
    assert result['profit_state'] == 'positive_profit'
    assert result['literal_growth_low_pct'] == '100'
    assert result['positive_base_growth_verified'] is True
    assert money_range('盈利：1.2～1.4亿元') == (Decimal('120000000'), Decimal('140000000'), Decimal('10000000'), Decimal('10000000'))
    assert money_range('亏损：120万元–180万元')[:2] == (Decimal('-1800000'), Decimal('-1200000'))
    assert money_range('盈利：-100万元') is None


def test_turnaround_percentage_cannot_be_promoted_as_positive_base_growth():
    result = attributable_table(table('盈利：500万元～1,000万元', '亏损：2,098.80万元', '比上年同期上升：123.82%～147.65%'))
    assert result['profit_state'] == 'turnaround'
    assert result['previous_profit_yuan'] == '-20988000'
    assert result['literal_growth_low_pct'] == '123.82'
    assert result['positive_base_growth_verified'] is False
    assert result['calculated_growth_low_pct'] is None


@pytest.mark.parametrize('growth', ['比上年同期增长：900%～1000%', '不适用'])
def test_inconsistent_or_absent_growth_cannot_pass_positive_base_reconciliation(growth):
    assert attributable_table(table(growth=growth))['positive_base_growth_verified'] is False


def test_forecast_profit_scope_and_header_must_be_explicit():
    rows = table()
    rows[1][0] = '扣除非经常性损益后的净利润'
    assert attributable_table(rows) is None
    rows = table()
    rows[0] = ['项目', '修正前', '修正后']
    assert attributable_table(rows) is None
    assert attributable_table([['', '项目', '', '本报告期', '', '上年同期', '']]) is None


def test_loss_zero_base_and_signed_decline_remain_distinct():
    loss = attributable_table(table('亏损：120万元～180万元', '亏损：2280.35万元', '不适用'))
    assert loss['profit_state'] == 'continuing_loss'
    assert loss['positive_base_growth_verified'] is False
    zero = attributable_table(table('盈利：100万元～200万元', '盈利：0万元', '不适用'))
    assert zero['profit_state'] == 'mixed_or_zero'
    decline = attributable_table(table('盈利：80万元～90万元', '盈利：100万元', '比上年同期下降：10%～20%'))
    assert decline['literal_growth_low_pct'] == '-20'
    assert decline['positive_base_growth_verified'] is True


def test_reported_percentage_precision_explains_integer_rounding_without_a_fixed_tolerance():
    coarse = attributable_table(table('盈利：53,500万元–60,800万元', '盈利：11,128万元', '比上年同期增长：381%–446%'))
    assert coarse['positive_base_growth_verified'] is True
    precise = attributable_table(table('盈利：53,500万元–60,800万元', '盈利：11,128万元', '比上年同期增长：381.00%–446.00%'))
    assert precise['positive_base_growth_verified'] is False
    assert coarse['arithmetic_rule'] == 'overlapping_intervals_at_reported_decimal_precision'


def test_rounded_money_can_explain_a_single_reported_growth_percentage():
    result = attributable_table(table('盈利：338.84万元', '盈利：72.42万元', '比上年同期增长：367.92%'))
    assert result['positive_base_growth_verified'] is True
    assert result['literal_growth_low_pct'] == result['literal_growth_high_pct'] == '367.92'


def test_both_forecast_endpoints_need_one_common_previous_profit_not_separate_bases():
    result = attributable_table(table('盈利：1.00万元～2.00万元', '盈利：1万元', '比上年同期增长：100.00%'))
    assert result['positive_base_growth_verified'] is False
    assert result['compatible_previous_profit_interval_yuan'] is None


def test_profit_to_loss_percentage_uses_signed_amounts():
    result = attributable_table(table('亏损：10万元～20万元', '盈利：100万元', '比上年同期下降：110%～120%'))
    assert result['profit_state'] == 'profit_to_loss'
    assert result['positive_base_growth_verified'] is True
    wrong = attributable_table(table('亏损：10万元～20万元', '盈利：100万元', '比上年同期下降：10%～20%'))
    assert wrong['positive_base_growth_verified'] is False
