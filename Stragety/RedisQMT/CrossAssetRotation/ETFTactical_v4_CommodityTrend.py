# -*- coding: utf-8 -*-
# Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window year --trend-only
# No live entry. Three domestic commodity ETFs, MA20>MA60, positive 60-day momentum leadership.
# Entry 09:31--09:40 with completed-minute MA20/midpoint confirmation; execution next minute.
# Hold until MA60 break; 8% hard stop, 10% profit arms 6% trail; no expiry/re-entry churn.
# Full cash, no leverage, minimum fee 5; fixed research hypothesis, not validated performance.
STRATEGY = 'ETFTACTICALV4'
MAX_PRIMARY_POSITIONS = 0
MAX_PRIMARY_ENTRIES = 0
PRIMARY_BREADTH_LOOKBACK = 5

COMMODITY_CODES = ('159980.SZ', '159981.SZ', '159985.SZ')
REVERSION_CODES = ()
CODES = COMMODITY_CODES + REVERSION_CODES
MAX_SECONDARY_ENTRIES = 2
MIN_AVERAGE_TURNOVER = 3e7
SECONDARY_WEIGHT = 1.
SECONDARY_STOP = .08
COMMODITY_MOMENTUM_DAYS = 20
COMMODITY_TRAILING_ARM = .10
COMMODITY_TRAILING_DRAWDOWN = .06
COMMODITY_MAX_HOLD_DAYS = 20
COMMODITY_HOLD_DAYS = 10
REVERSION_MA_DAYS = 200
REVERSION_RSI_MAX = 10
REVERSION_PROFIT = .02
REVERSION_HOLD_DAYS = 5
REVERSION_RECOVERY_MA_DAYS = 5
SECONDARY_ENTRY_START = '093100'
SECONDARY_ENTRY_END = '094000'
MEAN_EXIT_SLIPPAGE = .003
MEAN_EXIT_FEE_RATE = .0001
MEAN_EXIT_MIN_FEE = 5.


def secondary_signals(daily, index_down):
    result = {}
    for code in COMMODITY_CODES:
        frame = daily[code]
        ma20 = frame.close.rolling(20).mean()
        ma60 = frame.close.rolling(60).mean()
        momentum = frame.close.pct_change(60, fill_method=None)
        good = (frame.close.gt(ma20) & ma20.gt(ma60) & momentum.gt(0)
                & frame.amount.rolling(20).mean().ge(MIN_AVERAGE_TURNOVER))
        result[code] = dict(ma20=float(ma20.iloc[-1]), ma60=float(ma60.iloc[-1]),
            score=float(momentum.iloc[-1]), good=bool(good.iloc[-1]), is_reversion=False)
    eligible = [code for code in COMMODITY_CODES if result[code]['good']]
    leader = max(eligible, key=lambda code: result[code]['score']) if eligible else None
    for code in COMMODITY_CODES:
        result[code]['leader'] = code == leader
    return result


def secondary_entry(signal, bar, midpoint, time, enabled):
    return bool(enabled and bar.get('tradable',True) and SECONDARY_ENTRY_START<=time<=SECONDARY_ENTRY_END
                and signal['leader'] and bar['close']>=signal['ma20'] and bar['close']>=midpoint)


def secondary_exit(position, signal, bar, time, age):
    if not bar.get('tradable',True):
        return ''
    entry = position['buy_notional']/position['bought']
    close = float(bar['close'])
    peak = max(position.get('trend_peak',entry),close)
    position['trend_peak'] = peak
    if close<=entry*(1-SECONDARY_STOP):
        return 'hard-stop'
    if peak>=entry*(1+COMMODITY_TRAILING_ARM) and close<=peak*(1-COMMODITY_TRAILING_DRAWDOWN):
        return 'trend-trail'
    if close<signal['ma60']:
        return 'MA60-break'
    return ''
