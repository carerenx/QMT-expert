from datetime import datetime, timedelta, timezone

from Stragety.ArchiveRotation.inspect_earnings_forecast_pilot import inspect_notice


def notice():
    return dict(code='603733', title='2021年第一季度业绩预增公告', file='source.pdf', sha256='example',
                publication_date='2021-04-15', is_revision=False,
                publication_timestamp=int(datetime(2021, 4, 15, tzinfo=timezone(timedelta(hours=8))).timestamp() * 1000))


def test_forecast_literal_keeps_attributable_and_deducted_profit_separate_and_not_yet_tradable():
    pages = ['证券代码：603733。业绩期间2021年1月1日至2021年3月31日。'
             '预计2021年第一季度实现归属于上市公司股东的净利润为1000万元，同比增加156.25%至186.84%。'
             '归属于上市公司股东的扣除非经常性损益的净利润同比增加184.77%至217.62%。']
    result = inspect_notice(notice(), pages)
    assert result['literal_growth_fields_verified'] is True
    assert result['attributable_profit_growth_low_pct'] == '156.25'
    assert result['attributable_profit_growth_high_pct'] == '186.84'
    assert result['comparison_period'] == '2020Q1'
    assert result['timestamp_is_midnight_bucket'] is True
    assert result['actual_release_time_verified'] is False
    assert result['eligible_for_backtest'] is False


def test_wrong_issuer_old_body_period_or_date_disagreement_cannot_promote_a_growth_field():
    text = ('证券代码：603733。2021年1月1日至3月31日。'
            '预计2021年第一季度实现归属于上市公司股东的净利润同比增加100%至200%。')
    for pages in ([text.replace('603733', '600001')], [text.replace('2021年', '2020年')]):
        assert inspect_notice(notice(), pages)['attributable_profit_growth_low_pct'] is None
    event = notice()
    event['publication_date'] = '2021-04-16'
    assert inspect_notice(event, [text])['attributable_profit_growth_low_pct'] is None


def test_conflicting_forecast_versions_or_mixed_profit_scopes_are_kept_pending():
    prefix = '证券代码：603733。2021年1月1日至3月31日。'
    changes = ('预计2021年第一季度实现归属于上市公司股东的净利润同比增长100%至200%。'
               '预计2021年第一季度实现归属于上市公司股东的净利润同比增长150%至250%。')
    result = inspect_notice(notice(), [prefix + changes])
    assert result['distinct_attributable_growth_ranges'] == 2
    assert result['literal_growth_fields_verified'] is False
    mixed = '预计2021年第一季度实现归属于上市公司股东的净利润扣除非经常性损益后同比增长100%至200%。'
    assert inspect_notice(notice(), [prefix + mixed])['literal_growth_fields_verified'] is False


def test_background_growth_from_another_year_is_not_used_as_current_forecast():
    pages = ['证券代码：603733。2021年1月1日至3月31日。'
             '预计2021年第一季度营业收入同比增长100%至200%。'
             '2020年第一季度归属于上市公司股东的净利润同比增长300%至400%。']
    result = inspect_notice(notice(), pages)
    assert result['checks']['explicit_period_matches'] is True
    assert result['attributable_profit_growth_low_pct'] is None


def test_tables_need_metadata_and_consistent_financial_terms_and_remain_nontradable():
    pages = ['证券代码：603733。2021年1月1日至3月31日。']
    rows = [['项目', '本报告期', '上年同期'],
            ['归属于上市公司股东的净利润', '盈利：100万元～120万元', '盈利：50万元'],
            [None, '比上年同期增长：100%～140%', '']]
    tables = [dict(page=1, table=1, rows=rows)]
    result = inspect_notice(notice(), pages, tables)
    assert result['table_amount_fields_verified'] is True
    assert result['table_positive_base_growth_verified'] is True
    assert result['eligible_for_backtest'] is False
    assert inspect_notice(notice(), ['证券代码：600001。2021年1月1日至3月31日。'], tables)[
        'table_amount_fields_verified'] is False
    different = [rows[0], ['归属于上市公司股东的净利润', '盈利：200万元～240万元', '盈利：100万元'], rows[2]]
    result = inspect_notice(notice(), pages, tables + [dict(page=2, table=1, rows=different)])
    assert result['distinct_table_terms'] == 2
    assert result['table_amount_fields_verified'] is False


def test_combined_annual_and_quarter_documents_do_not_mix_earlier_comparison_periods():
    event = notice()
    event['title'] = '2020年度业绩快报及2021年第一季度业绩预告'
    pages = ['证券代码：603733。2021年1月1日至3月31日。']
    rows = [['项目', '本报告期', '上年同期'],
            ['归属于上市公司股东的净利润', '盈利：100万元～120万元', '盈利：50万元'],
            [None, '比上年同期增长：100%～140%', '']]
    result = inspect_notice(event, pages, [dict(page=1, table=1, rows=rows)])
    assert result['checks']['single_financial_period_title'] is False
    assert result['table_terms'] == []
    assert result['table_positive_base_growth_verified'] is False


def test_chain_scope_preserves_negative_forecast_titles_as_observed_updates():
    event = notice()
    event.update(title='2021年度第一季度业绩预亏公告', collection_scope='q1_chain')
    result = inspect_notice(event, ['证券代码：603733。2021年1月1日至3月31日。'])
    assert result['checks']['title_in_pilot_scope'] is True
    assert result['checks']['single_financial_period_title'] is True
    assert result['eligible_for_backtest'] is False
