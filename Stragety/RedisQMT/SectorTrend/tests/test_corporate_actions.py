"""Split price-unit causality and dividend cash settlement."""
import pandas as pd

from Stragety.RedisQMT.SectorTrend.core.corporate_actions import adjusted_daily,apply_actions,receivable_value


def history():
    return {'ETF':pd.DataFrame(dict(open=[10.,5.,5.1],high=[10.,5.,5.1],low=[10.,5.,5.1],
        close=[10.,5.,5.1],volume=[100.,200.,200.],amount=[1000.,1000.,1020.]),
        index=['20260702','20260703','20260706'])}


def test_split_is_applied_only_from_its_effective_session_without_mutating_quotes():
    raw=history()
    actions=[dict(code='ETF',ex_date='20260703',cash_per_share=0.,ratio=2.)]
    assert adjusted_daily(raw,'20260702',actions)['ETF'].empty
    after=adjusted_daily(raw,'20260703',actions)['ETF']
    assert after.close.iloc[-1]==5. and after.volume.iloc[-1]==200.
    assert raw['ETF'].close.iloc[0]==10.
    position=dict(quantity=100,bought=100,buy_notional=1000.,trend_peak=11.)
    state=dict(cash=50.,positions={'ETF':position})
    apply_actions(state,'20260703',actions,raw)
    assert position['quantity']==200 and position['bought']==200
    assert position['buy_notional']==1000. and position['trend_peak']==5.5
    assert state['cash']==50. and receivable_value(state)==0.


def test_cash_distribution_is_wealth_but_cannot_fund_trades_until_payment_day():
    raw=history()
    actions=[dict(code='ETF',ex_date='20260703',pay_date='20260706',cash_per_share=.1,ratio=1.)]
    position=dict(quantity=100,bought=100,buy_notional=1000.)
    state=dict(cash=50.,positions={'ETF':position})
    apply_actions(state,'20260703',actions,raw)
    assert state['cash']==50. and receivable_value(state)==10.
    assert position['dividend_cash']==10.
    apply_actions(state,'20260706',actions,raw)
    assert state['cash']==60. and receivable_value(state)==0.
    assert len(state['dividend_payments'])==1


def test_unannounced_future_action_does_not_change_earlier_signal_prices():
    raw=history()
    future=[dict(code='ETF',ex_date='20260706',cash_per_share=0.,ratio=2.)]
    assert adjusted_daily(raw,'20260703',future)['ETF'].close.iloc[-1]==10.
