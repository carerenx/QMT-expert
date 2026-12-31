# -*- coding: utf-8 -*-
# Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window year --sector-rebound
# Corporate data: python -m Stragety.RedisQMT.SectorTrend.research.collect_actions
# No live entry. Fixed ten broad/sector ETFs; prior 3-day loss >=6%, RSI2<10, price below MA20.
# Rank worst 3-day return; 09:45--14:50 completed minute reclaims prior close and session midpoint.
# Next-minute entry, T+1; 6% stop, 3% profit, net-positive MA5 repair, or 5-session expiry.
# Full cash/no leverage, 100-share lots, minimum fee 5; research record in same directory.
# Past prices/holdings follow effective splits; dividend rights are included and paid only on payment date.
STRATEGY='SECTORREBOUNDV2'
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
        close=frame.close
        delta=close.diff()
        gain=delta.clip(lower=0).ewm(alpha=.5,adjust=False,min_periods=20).mean()
        loss=(-delta.clip(upper=0)).ewm(alpha=.5,adjust=False,min_periods=20).mean()
        rsi=float((100*gain/(gain+loss).replace(0,float('nan'))).iloc[-1])
        change=float(close.iloc[-1]/close.iloc[-4]-1)
        result[code]=dict(score=change,prior_close=float(close.iloc[-1]),
            recovery_ma5=float(close.tail(5).mean()),is_reversion=True,
            good=change<=-.06 and rsi<10 and close.iloc[-1]<close.tail(20).mean()
                 and float(frame.amount.tail(20).mean())>=3e7)
    eligible=[code for code in CODES if result[code]['good']]
    leader=min(eligible,key=lambda code:result[code]['score']) if eligible else None
    for code in CODES:
        result[code]['leader']=code==leader
    return result


def secondary_entry(signal,bar,midpoint,time,enabled):
    return bool(enabled and bar.get('tradable',True) and '094500'<=time<='145000'
                and signal['leader'] and bar['close']>=signal['prior_close'] and bar['close']>=midpoint)


def secondary_exit(position,signal,bar,time,age):
    if not bar.get('tradable',True):
        return ''
    entry=(position['buy_notional']-position.get('dividend_cash',0.))/position['bought']
    if bar['close']<=entry*.94:
        return 'hard-stop'
    if bar['close']>=entry*1.03:
        return 'repair-profit'
    proceeds=position['quantity']*float(bar['low'])*.997
    net=position['sell_notional']-position['sell_fee']+proceeds-max(5.,proceeds*.0001)-position['buy_notional']-position['buy_fee']+position.get('dividend_cash',0.)
    if bar['close']>=signal['recovery_ma5'] and net>0:
        return 'MA5-repair'
    if age>=5*240 and time>='145000':
        return 'repair-expiry'
    return ''
