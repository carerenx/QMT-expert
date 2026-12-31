# -*- coding: utf-8 -*-
# Offline year-data acquisition: python -m Stragety.RedisQMT.CrossAssetRotation.research.year_data
# This policy has no live entry. Backtest commands and verification scope: README.md.
# Weak index (<MA60): commodity MA20/20-day momentum leadership; gold/foreign oversold RSI2<10 above MA200.
# Commodity: 4% stop, 6% arm/3% trail, 10-day expiry extended to max20 while leadership persists.
# Reversion: 4% stop, 2% target, MA5 net-profit recovery, max5 sessions. One shared cash budget; no leverage.
# ETF policy migrated from A144 v17, not claimed as an independent discovery. Source kept independent.
import math
import pandas as pd

STRATEGY = 'ETFTACTICALV2'
MAX_PRIMARY_POSITIONS = 0
MAX_PRIMARY_ENTRIES = 0
PRIMARY_BREADTH_LOOKBACK = 5

COMMODITY_CODES = ('159980.SZ', '159981.SZ', '159985.SZ')
REVERSION_CODES = ('518880.SH', '513100.SH', '513500.SH', '159920.SZ')
CODES = COMMODITY_CODES + REVERSION_CODES
MAX_SECONDARY_ENTRIES = 2
MIN_AVERAGE_TURNOVER = 3e7
SECONDARY_WEIGHT = 1.
SECONDARY_STOP = .04
COMMODITY_MOMENTUM_DAYS = 20
COMMODITY_TRAILING_ARM = .06
COMMODITY_TRAILING_DRAWDOWN = .03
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
        average = frame.close.rolling(20, min_periods=20).mean()
        momentum = frame.close.pct_change(COMMODITY_MOMENTUM_DAYS, fill_method=None)
        good = frame.close.gt(average) & momentum.gt(0) & frame.amount.rolling(20).mean().ge(MIN_AVERAGE_TURNOVER)
        result[code] = dict(ma20=float(average.iloc[-1]), score=float(momentum.iloc[-1]),
                            good=bool(good.iloc[-1]), index_down=index_down, is_reversion=False)
    eligible = [code for code in COMMODITY_CODES if result[code]['good']]
    winner = max(eligible, key=lambda code: result[code]['score']) if eligible else None
    for code in COMMODITY_CODES:
        result[code]['leader'] = code == winner
    for code in REVERSION_CODES:
        frame = daily[code]
        delta = frame.close.diff()
        gain = delta.clip(lower=0).ewm(alpha=.5, adjust=False, min_periods=20).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=.5, adjust=False, min_periods=20).mean()
        rsi = 100 * gain / (gain + loss).replace(0, float('nan'))
        good = (frame.close.gt(frame.close.rolling(REVERSION_MA_DAYS).mean()) & rsi.lt(REVERSION_RSI_MAX)
                & frame.amount.rolling(20).mean().ge(MIN_AVERAGE_TURNOVER))
        result[code] = dict(score=float(rsi.iloc[-1]), good=bool(good.iloc[-1]),
                            prior_close=float(frame.close.iloc[-1]),
                            recovery_ma5=float(frame.close.tail(REVERSION_RECOVERY_MA_DAYS).mean()), is_reversion=True)
    eligible = [code for code in REVERSION_CODES if result[code]['good']]
    winner = min(eligible, key=lambda code: result[code]['score']) if eligible else None
    for code in REVERSION_CODES:
        result[code]['leader'] = code == winner
    return result


def secondary_entry(signal, bar, midpoint, time, enabled):
    if not bool(bar.get('tradable',True)):
        return False
    if not enabled or not SECONDARY_ENTRY_START <= time <= SECONDARY_ENTRY_END or not signal['leader']:
        return False
    if signal['is_reversion']:
        return bar['close'] >= signal['prior_close']
    return signal['index_down'] and bar['close'] >= signal['ma20'] and bar['close'] >= midpoint


def secondary_exit(position, signal, bar, time, age):
    if not bool(bar.get('tradable',True)):
        return ''
    entry = position['buy_notional'] / position['bought']
    close = float(bar['close'])
    change = close / entry - 1
    reversion = signal['is_reversion']
    if change <= -SECONDARY_STOP:
        return 'stop'
    if not reversion:
        peak = max(float(position.get('commodity_close_peak', entry)), close)
        position['commodity_close_peak'] = peak
        armed = position.get('commodity_trailing_armed', False) or change >= COMMODITY_TRAILING_ARM
        position['commodity_trailing_armed'] = armed
        if armed and close <= peak * (1 - COMMODITY_TRAILING_DRAWDOWN):
            return 'commodity-trailing-profit'
        if age >= COMMODITY_HOLD_DAYS * 240 and time >= '145000':
            continuing = signal['good'] and signal['leader'] and close >= signal['ma20']
            if age >= COMMODITY_MAX_HOLD_DAYS * 240 or not continuing:
                return 'holding_expiry'
        return ''
    if change >= REVERSION_PROFIT:
        return 'profit'
    proceeds = math.floor(bar['low'] * (1 - MEAN_EXIT_SLIPPAGE) * 1000 + 1e-8) / 1000 * position['quantity']
    net = (position['sell_notional'] - position['sell_fee'] + proceeds - max(MEAN_EXIT_MIN_FEE, proceeds * MEAN_EXIT_FEE_RATE)
           - position['buy_notional'] - position['buy_fee'])
    if close >= signal['recovery_ma5'] and net > 0:
        return 'mean_recovery'
    if age >= REVERSION_HOLD_DAYS * 240 and time >= '145000':
        return 'holding_expiry'
    return ''
