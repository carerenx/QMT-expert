# -*- coding: utf-8 -*-
# Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window year --sector
# Data check: python -m Stragety.RedisQMT.SectorTrend.research.prepare_data --daily-only
# Corporate data: python -m Stragety.RedisQMT.SectorTrend.research.collect_actions
# No live entry. Fixed ten broad/sector A-share ETFs; above MA20, MA20>MA60, positive 20-day momentum.
# Monday 10:00--10:30 strongest momentum entry; rotate only with 5 percentage-point leadership advantage.
# MA20 break, 6% stop, or profit 10% then 5% trail exits. T+1, full cash/no leverage, next-minute fill.
# Split-adjusted past signals/holdings and dividend receivables; dividends spendable only on payment date.
# Research declaration and limits: StrategicResearchDirectionsAndEffectivenessRecords.md.
import pandas as pd

STRATEGY='SECTORTRENDV1'
CODES=('510300.SH','510500.SH','159915.SZ','588000.SH','512880.SH',
       '512480.SH','512660.SH','512010.SH','159928.SZ','516160.SH')
MAX_PRIMARY_POSITIONS=0
MAX_PRIMARY_ENTRIES=0
PRIMARY_BREADTH_LOOKBACK=5
MAX_SECONDARY_ENTRIES=1
SECONDARY_WEIGHT=1.
REVERSION_RECOVERY_MA_DAYS=5


def secondary_signals(daily,index_down):
    result={}
    for code in CODES:
        frame=daily[code]
        ma20=float(frame.close.tail(20).mean())
        ma60=float(frame.close.tail(60).mean())
        momentum=float(frame.close.iloc[-1]/frame.close.iloc[-21]-1)
        result[code]=dict(ma20=ma20,score=momentum,is_reversion=False,
            good=float(frame.close.iloc[-1])>ma20>ma60 and momentum>0
                 and float(frame.amount.tail(20).mean())>=3e7)
    eligible=[code for code in CODES if result[code]['good']]
    leader=max(eligible,key=lambda code:result[code]['score']) if eligible else None
    for code in CODES:
        result[code]['leader']=code==leader
        result[code]['rotate']=leader is not None and result[leader]['score']>result[code]['score']+.05
    return result


def secondary_entry(signal,bar,midpoint,time,enabled):
    return bool(enabled and bar.get('tradable',True) and pd.Timestamp(str(bar.name)[:8]).weekday()==0
                and '100000'<=time<='103000' and signal['leader']
                and bar['close']>=signal['ma20'] and bar['close']>=midpoint)


def secondary_exit(position,signal,bar,time,age):
    if not bar.get('tradable',True):
        return ''
    entry=(position['buy_notional']-position.get('dividend_cash',0.))/position['bought']
    close=float(bar['close'])
    peak=max(position.get('trend_peak',entry),close)
    position['trend_peak']=peak
    if close<=entry*.94:
        return 'hard-stop'
    if peak>=entry*1.10 and close<=peak*.95:
        return 'trend-trail'
    if close<signal['ma20']:
        return 'MA20-break'
    if pd.Timestamp(str(bar.name)[:8]).weekday()==0 and time>='100000' and signal['rotate']:
        return 'weekly-leadership'
    return ''
