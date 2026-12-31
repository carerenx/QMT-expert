# -*- coding: utf-8 -*-
# Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window year --portfolio-brake
# No live entry. Three commodity ETFs, MA20>MA60, positive 60-day momentum leadership.
# 09:31--09:40 completed-minute MA20/midpoint entry; next-minute execution.
# 8% stop, profit 10% arms 6% trail, MA60 break; no holding-age expiry.
# Account high-water drawdown >=10%: next-minute liquidation, no new buys for the research cycle.
# Full cash/no leverage; study and limitations: StrategicResearchDirectionsAndEffectivenessRecords.md.
STRATEGY='ETFTACTICALV6'
MAX_PRIMARY_POSITIONS=0
MAX_PRIMARY_ENTRIES=0
PRIMARY_BREADTH_LOOKBACK=5
CODES=('159980.SZ','159981.SZ','159985.SZ')
MAX_SECONDARY_ENTRIES=2
MIN_AVERAGE_TURNOVER=3e7
SECONDARY_WEIGHT=1.
SECONDARY_STOP=.08
COMMODITY_TRAILING_ARM=.10
COMMODITY_TRAILING_DRAWDOWN=.06
REVERSION_RECOVERY_MA_DAYS=5


def secondary_signals(daily,index_down):
    result={}
    for code in CODES:
        frame=daily[code]
        ma20=frame.close.rolling(20).mean()
        ma60=frame.close.rolling(60).mean()
        momentum=frame.close.pct_change(60,fill_method=None)
        good=(frame.close.gt(ma20)&ma20.gt(ma60)&momentum.gt(0)
              &frame.amount.rolling(20).mean().ge(MIN_AVERAGE_TURNOVER))
        result[code]=dict(ma20=float(ma20.iloc[-1]),ma60=float(ma60.iloc[-1]),
            score=float(momentum.iloc[-1]),good=bool(good.iloc[-1]),is_reversion=False)
    eligible=[code for code in CODES if result[code]['good']]
    leader=max(eligible,key=lambda code:result[code]['score']) if eligible else None
    for code in CODES:
        result[code]['leader']=code==leader
    return result


def secondary_entry(signal,bar,midpoint,time,enabled):
    return bool(enabled and bar.get('tradable',True) and '093100'<=time<='094000'
                and signal['leader'] and bar['close']>=signal['ma20'] and bar['close']>=midpoint)


def secondary_exit(position,signal,bar,time,age):
    if not bar.get('tradable',True):
        return ''
    entry=position['buy_notional']/position['bought']
    close=float(bar['close'])
    peak=max(position.get('trend_peak',entry),close)
    position['trend_peak']=peak
    if close<=entry*(1-SECONDARY_STOP):
        return 'hard-stop'
    if peak>=entry*(1+COMMODITY_TRAILING_ARM) and close<=peak*(1-COMMODITY_TRAILING_DRAWDOWN):
        return 'trend-trail'
    if close<signal['ma60']:
        return 'MA60-break'
    return ''


def update_risk(state,equity):
    state['risk_peak']=max(state.get('risk_peak',state['initial_cash']),equity)
    if equity<=state['risk_peak']*.90:
        state['risk_stopped']=True
    return bool(state.get('risk_stopped',False))
