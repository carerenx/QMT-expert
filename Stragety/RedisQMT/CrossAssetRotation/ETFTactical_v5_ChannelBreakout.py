# -*- coding: utf-8 -*-
# Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window year --breakout
# No live entry. Three commodity ETFs, positive 20-day momentum leadership and prior-20-day high breakout.
# Completed-minute signal 09:31--14:50, next-minute execution; prior-10-day low exit or 8% hard stop.
# No age expiry or profit target/trail. Full cash without leverage, 100-share lots and minimum fee 5.
# Development hypothesis and limitations: StrategicResearchDirectionsAndEffectivenessRecords.md.
STRATEGY='ETFTACTICALV5'
CODES=('159980.SZ','159981.SZ','159985.SZ')
MAX_PRIMARY_POSITIONS=0
MAX_PRIMARY_ENTRIES=0
PRIMARY_BREADTH_LOOKBACK=5
MAX_SECONDARY_ENTRIES=2
SECONDARY_WEIGHT=1.
REVERSION_RECOVERY_MA_DAYS=5
MIN_AVERAGE_TURNOVER=3e7
SECONDARY_STOP=.08


def secondary_signals(daily,index_down):
    result={}
    for code in CODES:
        frame=daily[code]
        momentum=float(frame.close.iloc[-1]/frame.close.iloc[-21]-1)
        result[code]=dict(score=momentum,breakout=float(frame.high.tail(20).max()),
            channel_low=float(frame.low.tail(10).min()),is_reversion=False,
            good=momentum>0 and float(frame.amount.tail(20).mean())>=MIN_AVERAGE_TURNOVER)
    eligible=[code for code in CODES if result[code]['good']]
    leader=max(eligible,key=lambda code:result[code]['score']) if eligible else None
    for code in CODES:
        result[code]['leader']=code==leader
    return result


def secondary_entry(signal,bar,midpoint,time,enabled):
    return bool(enabled and bar.get('tradable',True) and '093100'<=time<='145000'
                and signal['leader'] and bar['close']>signal['breakout'])


def secondary_exit(position,signal,bar,time,age):
    if not bar.get('tradable',True):
        return ''
    entry=position['buy_notional']/position['bought']
    if bar['close']<=entry*(1-SECONDARY_STOP):
        return 'hard-stop'
    if bar['close']<signal['channel_low']:
        return 'channel-break'
    return ''
