from io import StringIO
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from Stragety.ArchiveRotation.execution import ExitPlan, Rule, execution_quote, load_panel, order_quantity, replay
from Stragety.ArchiveRotation.ArchiveRotation_v04_WalkForwardRanking import LABEL_HOLD, causal_scores
from Stragety.ArchiveRotation.ArchiveRotation_v06_IndustryRotation import apply_industry_snapshots, grouped_scores
from Stragety.ArchiveRotation.ArchiveRotation_v08_MarketChannel import exposure_state
from Stragety.ArchiveRotation.audit_reference_changes import reference_bridge
from Stragety.ArchiveRotation.audit_return_concentration import reconcile
from Stragety.ArchiveRotation.ArchiveRotation_v12_IndexTrendGate import trend_gate
from Stragety.ArchiveRotation.online_ranking import causal_scores as fit_scores
from Stragety.ArchiveRotation.ArchiveRotation_v15_TotalCapitalization import make_scores as capitalization_scores
from Stragety.ArchiveRotation.ArchiveRotation_v16_ProfitableSmallCaps import scores_for as profitable_scores
from Stragety.ArchiveRotation.ArchiveRotation_v18_LiquidityRegime import features as cohort_features
from Stragety.ArchiveRotation import diagnose_liquidity_overnight as timing_events
from Stragety.ArchiveRotation.audit_held_distributions import audit as audit_distributions, read_actions
from Stragety.ArchiveRotation.verify_distribution_notices import named_cash_terms, published_reference_cash, verify_terms
from Stragety.ArchiveRotation.collect_distribution_notices import implementation_title


@pytest.mark.parametrize('title,expected', [('2020年度权益分配实施公告', True),
                                         ('2020年度权益分派实施公告', True),
                                         ('2020年度权益分配预案', False)])
def test_distribution_implementation_title_accepts_both_written_forms(title, expected):
    assert implementation_title(title) is expected


@pytest.mark.parametrize('virtual_transfer', [.392, .4])
def test_reviewed_transfer_reference_is_distinct_from_actual_new_shares(virtual_transfer):
    pages = ['证券代码：603500\nA股每股现金红利0.2元\n每股转增股份0.4股\n'
             '2021/4/30 2021/5/6 2021/5/7 2021/5/6\n'
             '除权（息）参考价格=（前收盘价格-0.1960）÷（1+0.3920）']
    event = dict(code='sh603500', record_day=20210430, ex_day=20210506,
                 share_listing_day=20210507, cash_payment_day=20210506,
                 gross_cash_per_share=.2, capital_transfer_per_share=.4,
                 reference_cash_per_share=.196, reference_transfer_per_share=virtual_transfer)
    if virtual_transfer == .392:
        verify_terms(event, pages)
    else:
        with pytest.raises(ValueError, match='reference transfer'):
            verify_terms(event, pages)


def test_named_cash_before_amount_keeps_gross_terms_separate_from_tax_rates():
    pages = ['证券代码：000096。每10股派现金0.20元人民币（含税，扣税后每10股派0.18元）；'
             '本次不进行资本公积金转增股本。股权登记日为：2021年6月17日；'
             '除权除息日为：2021年6月18日。现金红利将于2021年6月18日划入账户。']
    notice = dict(code='000096', announcement_date='2021-06-10', url='source', file='notice.pdf', sha256='test')
    event = standard_candidate(notice, pages)
    assert event['gross_cash_per_share'] == .02
    assert event['record_day'] == 20210617
    assert event['cash_payment_day'] == 20210618
    assert event['capital_transfer_per_share'] == 0
    verify_terms(event, pages)


@pytest.mark.parametrize('text', ['每10股派现金0.20元人民币(扣税后)',
                                 '每10股派现金0.20元人民币(含税)。每10股派0.30元人民币现金'])
def test_named_cash_before_amount_rejects_net_only_or_conflicting_gross_terms(text):
    with pytest.raises(ValueError, match='missing or ambiguous'):
        named_cash_terms(text)


def test_missing_distribution_verb_requires_explicit_gross_cash_units():
    assert named_cash_terms('每10股3.000000元人民币现金(含税;扣税后每10股派2.700000元)') == .3
    with pytest.raises(ValueError, match='missing or ambiguous'):
        named_cash_terms('每10股2.700000元人民币现金(扣税后)')
    with pytest.raises(ValueError, match='missing or ambiguous'):
        named_cash_terms('每10股3.000000元人民币现金(含税)。每10股派4.000000元人民币现金')


@pytest.mark.parametrize('changes', [{}, {'gross_cash_per_share': .245528},
                                     {'reference_cash_per_share': .25}, {'capital_transfer_per_share': .1}])
def test_reviewed_named_cash_keeps_actual_and_reference_amounts_separate(changes):
    pages = ['证券代码：002942。回购专户不参与。每10股派2.500000元人民币现金；不送红股，'
             '不以资本公积金转增股本。除权除息价格=股权登记日收盘价-0.245528元/股。'
             '股权登记日为：2023年6月15日，除权除息日为：2023年6月16日。'
             '现金红利将于2023年6月16日划入账户。']
    event = dict(code='sz002942', source_format='sz_cash_reviewed', record_day=20230615,
                 ex_day=20230616, share_listing_day=None, cash_payment_day=20230616,
                 gross_cash_per_share=.25, capital_transfer_per_share=0, reference_cash_per_share=.245528)
    event.update(changes)
    if changes:
        with pytest.raises(ValueError):
            verify_terms(event, pages)
    else:
        verify_terms(event, pages)
    with pytest.raises(ValueError, match='individual share/reference review'):
        named_cash_terms(''.join(pages))


@pytest.mark.parametrize('reference', [.1042469, .106])
def test_reviewed_zero_bonus_and_per_total_stock_reference_are_distinct(reference):
    pages = ['证券代码：002658。每10股派1.060000元人民币现金，送红股0股，'
             '不以资本公积金转增股本。股权登记日为：2020年5月18日；'
             '除权除息日为：2020年5月19日；现金红利将于2020年5月19日派发。'
             '除权除息参考价格=除权除息日前一日收盘价-按股权登记日的总股本折算每股现金红利(0.1042469元/股)。']
    event = dict(code='sz002658', source_format='sz_cash_reviewed', record_day=20200518,
                 ex_day=20200519, share_listing_day=None, cash_payment_day=20200519,
                 gross_cash_per_share=.106, capital_transfer_per_share=0, reference_cash_per_share=reference)
    if reference == .1042469:
        verify_terms(event, pages)
    else:
        with pytest.raises(ValueError, match='gross/reference'):
            verify_terms(event, pages)
from Stragety.ArchiveRotation.parse_distribution_candidates import standard_candidate
from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES, read_symbol
from Stragety.ArchiveRotation.supplement_minutes import reduce_day
from Stragety.ArchiveRotation.verify_minute_drawdown import reprice


def test_minute_cache_keeps_complete_day_and_rejects_gap():
    header = '<TICKER>,<DTYYYYMMDD>,<TIME>,<OPEN>,<HIGH>,<LOW>,<CLOSE>,<VOL>'
    rows = [header]
    for day, times in [(20250102, REGULAR_MINUTES), (20250103, REGULAR_MINUTES[:-1])]:
        rows.extend(f'sh600000,{day},{stamp},12,12,12,12,200' for stamp in times)
    panel, audit = read_symbol(StringIO('\n'.join(rows)), 'sh600000', 2025)

    assert panel.day.tolist() == [20250102]
    assert panel.volume_931.iloc[0] == 200
    assert audit['incomplete'] == 1


def test_pre_2020_inputs_are_rejected_before_loading():
    with pytest.raises(ValueError, match='from 2020 onward'):
        load_panel(Path('unused_cache'), (2019, 2020))
    with pytest.raises(ValueError, match='from 2020 onward'):
        read_symbol(StringIO(''), 'sh600000', 2019)


def test_reference_cash_rejects_conflicting_published_formulas():
    assert published_reference_cash('前收盘价格-0.53元') == .53
    with pytest.raises(ValueError, match='ambiguous'):
        published_reference_cash('前收盘价格-0.53元，前收盘价-0.54元')


@pytest.mark.parametrize('label', ['除权除息日', '除息日'])
def test_named_cash_notice_keeps_page_numbers_out_of_split_dates(label):
    notice = dict(code='000042', announcement_date='2021-05-28', file='test.pdf', url='source', sha256='digest')
    pages = ['1\n股票代码：000042\n每10股派0.500000元人民币现金\n'
             f'股权登记日为：2021年6月2日，{label}为：2021年6月3',
             '2\n日。现金红利将于2021年6月3日通过托管机构支付。']
    event = standard_candidate(notice, pages)
    assert event['ex_day'] == event['cash_payment_day'] == 20210603
    assert event['gross_cash_per_share'] == .05
    assert event['share_listing_day'] is None
    with pytest.raises(ValueError):
        named_cash_terms('每10股派0.5元人民币现金。另每10股派0.6元人民币现金')
    with pytest.raises(ValueError):
        named_cash_terms('每10股派0.5元人民币现金。回购专用账户不参与分红')


def test_standard_cash_candidate_uses_declared_table_and_rejects_hidden_share_terms():
    notice = dict(code='600000', announcement_date='2025-06-01', file='test.pdf', url='source', sha256='digest')
    first = ('证券代码：600000\n每股分配比例\nA 股每股现金红利0.2元\n'
             '股权登记日 最后交易日 除权（息）日 现金红利发放日\n'
             '2025/6/6\n2025/6/9\n2025/6/9')
    candidate = standard_candidate(notice, [first])
    assert candidate['capital_transfer_per_share'] == 0
    assert candidate['share_listing_day'] is None
    with pytest.raises(ValueError):
        standard_candidate(notice, [first + '\n每股送股0.1股'])
    with pytest.raises(ValueError, match='on or after'):
        standard_candidate(notice | {'announcement_date': '2019-12-31'}, [first])


@pytest.mark.parametrize('changes', [{'reference_cash_per_share': .55}, {'share_listing_day': 20250609}])
def test_notice_distinguishes_cash_entitlement_from_reference_and_absent_share_date(changes):
    event = dict(code='sh603551', record_day=20250606, ex_day=20250609,
                 share_listing_day=None, cash_payment_day=20250609,
                 gross_cash_per_share=.55, capital_transfer_per_share=0,
                 reference_cash_per_share=.53)
    pages = ['证券代码：603551\nA 股每股现金红利0.55元\n2025/6/6\n2025/6/9\n2025/6/9',
             '不转增股本。虚拟分派的现金红利=0.53元/股']
    verify_terms(event, pages)
    with pytest.raises(ValueError):
        verify_terms(event | changes, pages)


def test_action_audit_skips_out_of_scope_fields_before_interpreting_them():
    values = dict(interest=.1, bonus=0, gift=0, allot=0, allot_price=0, reform=0)
    raw = json.dumps({'600000.SH': [dict(date='20191231', interest='unreadable'),
                                    dict(date='20200106', **values),
                                    dict(date='20260101', interest='unreadable')]}).encode()
    maps, events, digest = read_actions(SimpleNamespace(read_bytes=lambda: raw), 20251231)
    assert maps == {'sh600000'}
    assert events == {(20200106, 'sh600000'): values}
    assert len(digest) == 64


def test_distribution_audit_uses_overnight_inventory_before_current_orders():
    dates = [20200102, 20200103, 20200106, 20200107]
    nav = pd.DataFrame({'day': dates})
    orders = pd.DataFrame({'day': dates[1:3], 'code': ['sh600000'] * 2,
                           'signed_shares': [100, -100]})
    reference = pd.DataFrame({'day': dates, 'code': ['sh600000'] * 4,
                              'daily_ref_close': [10, 10, 9.9, 9.9],
                              'execution_preclose': [10, 9.9, 9.9, 9.9]})
    values = dict(interest=.1, bonus=0, gift=0, allot=0, allot_price=0, reform=0)
    events = {(day, 'sh600000'): values for day in dates[1:3]}
    report = audit_distributions(nav, orders, reference, {'sh600000'}, events, [])
    assert report['held_reference_changes'] == 1
    assert report['events'][0]['day'] == dates[2]
    assert report['events'][0]['prior_shares'] == 100
    assert report['events'][0]['reference_matches'] is True
    assert report['positive_reference_gap_value'] == pytest.approx(10)
    assert report['verified_settlement_events'] == 0


@pytest.mark.parametrize('interval', [1, 5])
def test_exit_lifecycle_refills_partial_position_until_its_exit_is_due(interval):
    dates = [20200102, 20200103, 20200106, 20200107, 20200108, 20200109]
    scores = pd.DataFrame({'a': [1., 1., 1., float('nan'), float('nan'), float('nan')]}, index=dates)
    panel = pd.DataFrame([
        dict(day=day, code='a', open=10, close=10, previous_close=10, prior_market_close=10,
             open_932=10, open_933=10, high_931=10, low_932=10,
             volume_931=50, volume_932=50, volume_933=50)
        for day in dates
    ])
    due = pd.DataFrame({'a': [False, False, True, True, True, True]}, index=dates)
    _, _, orders = replay(panel, scores, pd.Series(1., index=dates), dates[1], dates[-1],
                           Rule('hold', 'test', 1, interval, 0, replenish=True), 10_000, 0, False,
                           exit_plan=ExitPlan(due, 20))
    assert orders.signed_shares.tolist() == [100, 100, -100, -100]


def test_morning_event_selection_cannot_read_current_afternoon_or_turnover():
    dates = pd.bdate_range('2020-01-02', periods=81).strftime('%Y%m%d').astype(int)
    columns = list('abcdefghij')
    data = {key: pd.DataFrame(value, index=dates, columns=columns)
            for key, value in [('close', 10.), ('close_1454', 10.), ('open_932', 10.),
                               ('execution_preclose', 10.), ('turnover_proxy', 100_000.),
                               ('risk_warning', 0)]}
    original = timing_events.signal_masks(data, 'morning_to_afternoon')
    for key in ('close', 'close_1454', 'turnover_proxy'):
        data[key].iloc[-1] = .01
    changed = timing_events.signal_masks(data, 'morning_to_afternoon')
    assert original['eligible_control'].iloc[-1].all()
    for name in original:
        pd.testing.assert_frame_equal(original[name], changed[name])


def test_failed_timing_exit_retains_marked_shares_and_charges_no_sale_fee(monkeypatch):
    dates = pd.bdate_range('2020-01-02', periods=81).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame([
        dict(day=day, code=str(code), close=9., turnover_proxy=100_000. + code * 10_000., close_1454=9.,
             open_1455=9., volume_1454=0., open_932=10., open_933=10.,
             volume_931=10_000., volume_932=10_000., volume_933=10_000.)
        for day in dates for code in range(10)
    ])
    reference = panel[['day', 'code']].assign(risk_warning=0, execution_preclose=10.)
    monkeypatch.setattr(timing_events, 'load_panel', lambda *args, **kwargs: panel)
    monkeypatch.setattr(timing_events, 'read_reference', lambda *args: reference)
    result, = timing_events.study(Path('unused'), Path('unused'), signal='low_turnover',
                                  window='morning_to_afternoon')
    expected = 800 * 9 / (800 * 10.01 + 5 + 800 * 10.01 * .00002) - 1
    assert result['matched_exits'] == 0
    assert result['marked_events'] == result['indicative_entries'] > 0
    assert result['notional_5000_marked_mean_net'] == pytest.approx(expected)


def test_cohort_index_keeps_prior_member_loss_and_ignores_future_rows():
    dates = pd.bdate_range('2020-01-02', periods=81).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame([
        dict(day=day, code=str(code), trading=1, close=1 if day == dates[-2] and code == 0 else 10,
             execution_preclose=10, risk_warning=0, turnover_proxy=50_000 + code * 10_000,
             float_value_proxy=1_000_000)
        for day in dates for code in range(10)
    ])
    score, gates, diagnostic = cohort_features(panel)
    # Today's price-floor exclusion cannot erase yesterday's member's loss.
    assert diagnostic.loc[dates[-2], 'return'] == pytest.approx(-.30)
    assert diagnostic.loc[dates[-1], 'return'] == 0
    short_score, short_gates, short_diagnostic = cohort_features(panel.loc[panel.day < dates[-1]])
    pd.testing.assert_frame_equal(score.iloc[:-1], short_score)
    pd.testing.assert_frame_equal(diagnostic.iloc[:-1], short_diagnostic)
    for name in gates:
        pd.testing.assert_series_equal(gates[name].iloc[:-1], short_gates[name])


def test_sector_membership_never_uses_next_snapshot_or_stale_removed_members():
    universe = pd.DataFrame({'day': [20200123, 20200225, 20200228, 20200302],
                             'code': ['a'] * 4})
    snapshots = pd.DataFrame({'snapshot': [20200131, 20200228],
                              'code': ['a', 'b'], 'industry': ['manufacturing', 'retail']})
    joined = apply_industry_snapshots(universe, snapshots)
    assert joined.day.tolist() == [20200225]
    assert joined.industry.tolist() == ['manufacturing']


def test_sector_selection_requires_a_finite_stock_score():
    sectors = pd.DataFrame([dict(day=20200131, industry='group', stocks=15, r20=.03)])
    candidates = pd.DataFrame([dict(day=20200131, industry='group', code='bad', r20=np.nan),
                               dict(day=20200131, industry='group', code='valid', r20=.10)])
    scores = grouped_scores(candidates, sectors, 'r20', 'r20')
    assert list(scores.columns) == ['valid']


def test_lifecycle_holds_after_rank_change_and_retries_blocked_exit():
    dates = [20250102, 20250103, 20250106, 20250107, 20250108]
    scores = pd.DataFrame({'a': [1, 0, 0, 0, 0], 'b': [0, 1, 1, 1, 1]}, index=dates)
    due = pd.DataFrame({'a': [False, False, True, False, False]}, index=dates)
    breadth = pd.Series(1., index=dates)
    bars = pd.DataFrame([
        dict(day=day, code=code, open=10, close=10, previous_close=10, prior_market_close=10,
             open_932=9 if (day == dates[3] and code == 'a') else 10, open_933=10,
             high_931=10, low_932=10, volume_931=10_000, volume_932=10_000)
        for day in dates for code in ('a', 'b')
    ])
    _, _, orders = replay(bars, scores, breadth, dates[1], dates[-1],
                          Rule('test', 'test', 1, 1, 0), 10_000, 0, False,
                          exit_plan=ExitPlan(due, 40))

    assert orders.code.tolist() == ['a', 'a', 'b']
    assert orders.day.tolist() == [dates[1], dates[-1], dates[-1]]


def test_lifecycle_cooldown_waits_for_complete_sessions_after_full_sale():
    dates = [20250102, 20250103, 20250106, 20250107, 20250108, 20250109]
    scores = pd.DataFrame({'a': [1.] * 6}, index=dates)
    due = pd.DataFrame({'a': [False, True, False, False, False, False]}, index=dates)
    breadth = pd.Series(1., index=dates)
    bars = pd.DataFrame([
        dict(day=day, code='a', open=10, close=10, previous_close=10, prior_market_close=10,
             open_932=10, open_933=10, high_931=10, low_932=10,
             volume_931=10_000, volume_932=10_000)
        for day in dates
    ])
    _, _, orders = replay(bars, scores, breadth, dates[1], dates[-1],
                          Rule('test', 'test', 1, 1, 0), 10_000, 0, False,
                          exit_plan=ExitPlan(due, 40, cooldown_sessions=2))

    assert orders.day.tolist() == [dates[1], dates[2], dates[-1]]
    assert orders.signed_shares.tolist() == [900, -900, 900]


def test_market_channel_keeps_state_until_opposite_past_channel_break():
    market = pd.Series([100.] * 60 + [101., 100.5, 101.5, 99., 100.])
    state = exposure_state(market)
    assert state.iloc[59:].tolist() == [0., 1., 1., 1., 0., 0.]


def test_index_gate_waits_for_warmup_and_ignores_future_prices():
    prices = pd.Series([10., 10., 11., 10., 9., 100.])
    original = trend_gate(prices, 3)
    changed = prices.copy()
    changed.iloc[-1] = .01
    assert original.tolist() == [0., 0., 1., 0., 0., 1.]
    pd.testing.assert_series_equal(original.iloc[:-1], trend_gate(changed, 3).iloc[:-1])


def test_replenishment_respects_capacity_each_day_and_adds_to_inventory():
    dates = [20250102, 20250103, 20250106, 20250107]
    scores = pd.DataFrame({'a': [1.] * 4}, index=dates)
    breadth = pd.Series(1., index=dates)
    bars = pd.DataFrame([
        dict(day=day, code='a', open=10, close=10, previous_close=10, prior_market_close=10,
             open_932=10, open_933=10, high_931=10, low_932=10,
             volume_931=100, volume_932=100)
        for day in dates
    ])
    _, nav, orders = replay(bars, scores, breadth, dates[1], dates[-1],
                            Rule('refill', 'test', 1, 20, 0, replenish=True), 10_000, 0, False)
    assert orders.signed_shares.tolist() == [200, 200, 200]
    assert nav.equity.iloc[-1] - nav.cash.iloc[-1] == 6000


def test_rank_buffer_retains_incumbent_until_outside_allowed_rank():
    dates = [20250102, 20250103, 20250106, 20250107]
    scores = pd.DataFrame({'a': [3., 2., 1., 1.], 'b': [2., 3., 3., 3.],
                           'c': [1., 1., 2., 2.]}, index=dates)
    breadth = pd.Series(1., index=dates)
    bars = pd.DataFrame([
        dict(day=day, code=code, open=10, close=10, previous_close=10, prior_market_close=10,
             open_932=10, open_933=10, high_931=10, low_932=10,
             volume_931=10_000, volume_932=10_000)
        for day in dates for code in ('a', 'b', 'c')
    ])
    _, _, orders = replay(bars, scores, breadth, dates[1], dates[-1],
                          Rule('buffer', 'test', 1, 1, 0, retention_rank=2), 10_000, 0, False)
    assert orders.code.tolist() == ['a', 'a', 'b']
    assert orders.day.tolist() == [dates[1], dates[-1], dates[-1]]


def test_quote_uses_completed_minute_capacity_and_blocks_limit_lock():
    bar = SimpleNamespace(open_932=10.10, open_933=10.20, high_931=10.12,
                          low_932=10.05, volume_931=100, volume_932=200)

    assert execution_quote(bar, 10.0, True, 10, False) == (10.09, 200)
    assert execution_quote(bar, 10.0, False, 10, False) == (10.21, 400)
    bar.open_932 = 9.00
    assert execution_quote(bar, 10.0, True, 0, False) is None


def test_growth_board_bands_and_star_board_minimum_order():
    bar = SimpleNamespace(code='sz300001', open_933=11.5, low_932=11.4, volume_932=1000)
    assert execution_quote(bar, 10., False, 0, False, 20200821) is None
    assert execution_quote(bar, 10., False, 0, False, 20200824) == (11.5, 2000)
    assert execution_quote(bar, 10., False, 0, True, 20200824) is None
    assert order_quantity('sh688001', 199, False) == 0
    assert order_quantity('sh688001', 217, False) == 217
    assert order_quantity('sh688001', 125, True, held=125) == 125
    assert order_quantity('sh688001', 120, True, held=125) == 0


def test_actual_minute_volume_caps_fill_without_enlarging_prior_order_capacity():
    bar = SimpleNamespace(open_933=10., low_932=10., volume_932=1000, volume_933=0)
    assert execution_quote(bar, 10., False, 0, False) is None
    bar.volume_933 = 50
    assert execution_quote(bar, 10., False, 0, False) == (10., 100)
    bar.volume_933 = 2000
    assert execution_quote(bar, 10., False, 0, False) == (10., 2000)


def test_contribution_reconciles_partial_exit_fees_and_unsold_inventory():
    trades = pd.DataFrame([
        dict(day=20200102, code='a', signed_shares=200, price=10., fee=5.),
        dict(day=20200103, code='a', signed_shares=-100, price=12., fee=5.),
    ])
    nav = pd.DataFrame([dict(day=20200103, equity=10_490., cash=9190.)])
    attribution = reconcile(nav, trades, {'a': 13.}, 10_000.)
    assert attribution['stock_contributions'] == {'a': 490.}
    with pytest.raises(ValueError, match='terminal equity'):
        reconcile(nav, trades, {'a': 14.}, 10_000.)


def test_weight_trim_uses_prior_marks_and_keeps_remaining_shares():
    dates = [20250102, 20250103, 20250106]
    scores = pd.DataFrame({'a': [2.] * 3, 'b': [1.] * 3}, index=dates)
    bars = pd.DataFrame([
        dict(day=day, code=code, open=29 if day == dates[2] and code == 'a' else 10,
             close=30 if day == dates[1] and code == 'a' else (29 if day == dates[2] and code == 'a' else 10),
             previous_close=30 if day == dates[2] and code == 'a' else 10,
             prior_market_close=30 if day == dates[2] and code == 'a' else 10,
             open_932=29 if day == dates[2] and code == 'a' else 10,
             open_933=29 if day == dates[2] and code == 'a' else 10,
             high_931=30 if day == dates[2] and code == 'a' else 10,
             low_932=29 if day == dates[2] and code == 'a' else 10,
             volume_931=10_000, volume_932=10_000, volume_933=10_000)
        for day in dates for code in ('a', 'b')
    ])
    _, _, orders = replay(bars, scores, pd.Series(1., index=dates), dates[1], dates[2],
                          Rule('trim', 'test', 2, 5, 0, replenish=True, trim_excess_fraction=.2),
                          10_000, 0, False)
    sales = orders.loc[orders.signed_shares.lt(0)]
    assert sales.code.tolist() == ['a']
    assert sales.signed_shares.tolist() == [-100]
    assert orders.loc[orders.code.eq('a')].signed_shares.sum() == 300


def test_total_and_float_size_differ_and_lagged_profit_cannot_see_current_flip():
    dates = pd.bdate_range('2020-01-02', periods=65).strftime('%Y%m%d').astype(int)
    panel = pd.DataFrame([
        dict(day=day, code=code, trading=1, close=10., source_close=10., risk_warning=0,
             turnover_proxy=60_000., total_value_10k=100. if code == 'a' else 200.,
             float_value_10k=90. if code == 'a' else 50.,
             pe_ttm=10. if day == dates[-1] else -10., pb=1., ps_ttm=1.)
        for day in dates for code in ('a', 'b')
    ])
    scores, _ = capitalization_scores(panel)
    assert scores['total'].loc[dates[-1]].idxmax() == 'a'
    assert scores['float'].loc[dates[-1]].idxmax() == 'b'
    profits = profitable_scores(panel)
    assert profits['profit'].loc[dates[-1]].notna().all()
    assert profits['profit_lag20'].loc[dates[-1]].isna().all()
    assert profits['profit_lag60'].loc[dates[-1]].isna().all()
    panel.loc[panel.code.eq('a') & panel.day.eq(dates[-1]), 'source_close'] = 10.10
    screened = profitable_scores(panel)
    assert pd.isna(screened['profit'].at[dates[-1], 'a'])


def test_reference_bridge_removes_split_price_discontinuity_only_after_event():
    data = pd.DataFrame([
        dict(code='a', day=20200102, daily_ref_close=20., execution_preclose=19.),
        dict(code='a', day=20200103, daily_ref_close=10., execution_preclose=10.),
        dict(code='a', day=20200106, daily_ref_close=11., execution_preclose=10.),
    ])
    result = reference_bridge(data)
    assert result.bridge.tolist() == [1., 2., 2.]
    assert result.reference_change.tolist() == [False, True, False]
    nominal = result.daily_ref_close.iloc[-1] / result.daily_ref_close.iloc[0] - 1
    bridged = (nominal + 1) * result.bridge.iloc[-1] / result.bridge.iloc[0] - 1
    assert nominal == pytest.approx(-.45)
    assert bridged == pytest.approx(.10)


def test_replay_uses_previous_scores_and_disposes_before_replacement():
    dates = [20250102, 20250103, 20250106]
    scores = pd.DataFrame({'a': [1.0, 0.0, 1.0], 'b': [0.0, 1.0, 0.0]}, index=dates)
    breadth = pd.Series(1.0, index=dates)
    panel = pd.DataFrame([
        dict(day=day, code=code, open=10, close=10, previous_close=10,
             prior_market_close=10, open_932=10, open_933=10, high_931=10,
             low_932=10, volume_931=10_000, volume_932=10_000)
        for day in dates for code in ['a', 'b']
    ])
    result, nav, orders = replay(panel, scores, breadth, dates[1], dates[-1],
                                 Rule('test', 'trend', 1, 1, 0.0), 10_000, 0, False)

    assert orders.code.tolist() == ['a', 'a', 'b']
    assert orders.day.tolist() == [dates[1], dates[2], dates[2]]
    assert orders.signed_shares.tolist() == [900, -900, 900]
    assert result['net_return'] < 0

    marks = {(day, code): np.full(len(REGULAR_MINUTES), 10.0)
             for day in dates[1:] for code in ['a', 'b']}
    marks[(dates[1], 'a')][20] = 9.0
    verified = reprice(nav, orders, set(), marks, 10_000)
    assert verified['drawdown_minute'] == [dates[1], REGULAR_MINUTES[20]]
    assert verified['minute_max_drawdown'] > result['max_drawdown']


def test_supplement_preserves_source_origin_and_share_units():
    dates = [f'2025-01-02 {stamp // 100:02}:{stamp % 100:02}:00' for stamp in REGULAR_MINUTES]
    rows = [dict(code=code, trade_time=stamp, open=10, high=10, low=10, close=10, vol=10_000)
            for code in ('600005.SH', '600000.SH') for stamp in dates]
    reduced, minutes, audit = reduce_day(pd.DataFrame(rows), 20250102, {'sh600000'})

    assert reduced.code.tolist() == ['sh600005']
    assert reduced.volume_931.iloc[0] == 100
    assert len(minutes.closes.iloc[0]) == 240
    assert audit['kept'] == 1


@pytest.mark.parametrize('holding_sessions', [LABEL_HOLD, 20])
def test_ranker_cannot_learn_labels_that_have_not_exited_by_decision(holding_sessions):
    rng = np.random.default_rng(13)
    x = rng.normal(size=(185, 110, 2)).astype(np.float32)
    y = x[:, :, 0].copy()
    mask = np.ones(y.shape, dtype=bool)
    dates = np.arange(len(y))
    original, fits = fit_scores(x, mask, y, dates, ('first', 'second'), label_hold=holding_sessions)
    changed = y.copy()
    changed[140 - holding_sessions:] *= -100
    other, _ = fit_scores(x, mask, changed, dates, ('first', 'second'), label_hold=holding_sessions)

    assert np.isfinite(original[140]).all()
    np.testing.assert_array_equal(original[140:160], other[140:160])
    assert not np.allclose(original[160], other[160])
    assert all(fit['last_label_sale'] <= fit['day'] for fit in fits)
    if holding_sessions == LABEL_HOLD:
        legacy, _ = causal_scores(x, mask, y, dates, ('first', 'second'))
        np.testing.assert_array_equal(original, legacy)


def test_daily_breadth_exit_and_point_in_time_st_admission():
    dates = [20250102, 20250103, 20250106, 20250107]
    scores = pd.DataFrame({'a': [2.0] * 4, 'b': [1.0] * 4}, index=dates)
    breadth = pd.Series([.6, .4, .7, .7], index=dates)
    panel = pd.DataFrame([
        dict(day=day, code=code, open=10, close=10, previous_close=10,
             execution_preclose=10, trading=1, risk_warning=int(code == 'a' and day == dates[-1]),
             open_932=10, open_933=10, high_931=10, low_932=10, volume_931=10_000, volume_932=10_000)
        for day in dates for code in ('a', 'b')
    ])
    rule = Rule('daily_gate', 'test', 1, 20, .48, daily_gate=True)
    _, _, orders = replay(panel, scores, breadth, dates[1], dates[-1], rule, 10_000, 0, False)

    assert orders.day.tolist() == dates[1:3]
    assert orders.signed_shares.tolist() == [900, -900]


def test_confirmed_suspension_retains_inventory_past_missing_writeoff_window():
    dates = pd.bdate_range('2025-01-02', periods=25).strftime('%Y%m%d').astype(int)
    scores = pd.DataFrame({'a': [1.] + [np.nan] * 24}, index=dates)
    breadth = pd.Series(1., index=dates)
    panel = pd.DataFrame([
        dict(day=day, code='a' if day == dates[1] else 'b',
             open=10, close=10, previous_close=10, prior_market_close=10,
             open_932=10, open_933=10, high_931=10, low_932=10,
             volume_931=10_000, volume_932=10_000)
        for day in dates
    ])
    suspended = {(day, 'a') for day in dates[2:]}
    result, nav, _ = replay(panel, scores, breadth, dates[1], dates[-1],
                            Rule('test', 'test', 1, 1, 0), 10_000, 0, False, suspended)

    assert result['suspended_stock_days'] == 23
    assert result['missing_writeoffs'] == []
    assert nav.equity.iloc[-1] == nav.equity.iloc[0]
