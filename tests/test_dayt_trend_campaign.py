import pandas as pd

from Stragety.MiniQMT_Stragety.DayT.DayT_v0631_TrendCampaignDayT import TrendCampaign


def test_trend_exit_waits_for_t_legs_and_protection_does_not_widen():
    campaign = TrendCampaign(strong=True, atr=5., breakout=130.)
    campaign.observe(100., 200, open_legs=True)
    assert campaign.phase == 'dayt'
    campaign.observe(100., 200, open_legs=False)
    assert campaign.phase == 'trend'
    assert campaign.stop == 80.
    campaign.observe(120., 200, open_legs=False)
    assert campaign.stop == 100.
    campaign.atr = 10.
    campaign.observe(101., 200, open_legs=False)
    assert campaign.stop == 100.
    campaign.observe(100., 200, open_legs=False)
    assert campaign.phase == 'exit'
    campaign.observe(110., 100, open_legs=False)
    assert campaign.phase == 'exit'
    campaign.observe(110., 0, open_legs=False)
    assert campaign.phase == 'cash'
    campaign.observe(130., 0, open_legs=False)
    assert campaign.phase == 'cash'
    campaign.observe(131., 0, open_legs=False)
    assert campaign.phase == 'entry'
    campaign.observe(131., 100, open_legs=False)
    assert campaign.phase == 'trend'
    assert campaign.peak == campaign.stop == 0.


def test_completed_history_sets_prior_atr_and_dividend_scales_protection():
    closes = pd.Series(range(100, 160), dtype=float)
    completed = pd.DataFrame(dict(close=closes, high=closes + 1, low=closes - 1))
    campaign = TrendCampaign(phase='trend', peak=164., stop=150.)
    campaign.prepare_day(completed, {'interest': 2.})
    assert campaign.strong
    assert campaign.breakout == 159.
    assert campaign.atr == 2.
    assert campaign.peak == 162.
    assert campaign.stop == 148.
