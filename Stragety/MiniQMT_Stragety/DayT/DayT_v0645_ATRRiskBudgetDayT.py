# -*- coding: utf-8 -*-
"""v0645 新底仓 ATR 风险预算。

信号模式（需要行情和账户连接）：
    python -m Stragety.MiniQMT_Stragety.DayT.DayT_v0645_ATRRiskBudgetDayT --mode signal
实盘（要求 Pipe 交易桥并交互确认）：
    python -m Stragety.MiniQMT_Stragety.DayT.DayT_v0645_ATRRiskBudgetDayT --mode live

沪深主板现价低于动态 MA5 超过 3%、高于动态 MA20，且 ATR14/昨收至少 7%。
建仓沿用基准现金的总预算 50%、单股金额上限 20% 和 1.5 万元自由现金门槛。
新增单股 1%、组合 3% 的 ATR 风险额度，按整手计算买入股数。
底仓沿用 v0644 按日振幅分两档，触及档位后从峰值回落 5% 时每档卖一手。
正反 T 默认关闭，外层日线风控只记录。详见 DayT_v0645_ATRRiskBudgetDayT.md。
"""
import math
import os
import sys

_STRATEGY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REPOSITORY_ROOT = os.path.dirname(os.path.dirname(_STRATEGY_ROOT))
for _module_root in (_REPOSITORY_ROOT, _STRATEGY_ROOT):
    if _module_root not in sys.path:
        sys.path.insert(0, _module_root)

# ── L1: 底仓分批止盈 ──
# 每一档是相对持仓成本的固定倍数。命中一次卖一手，卖出后不再上抬、不买回。
# 这是仓位决策，不是交易：它承担"顶部不可知"的风险，用分批换取平均价。
LADDER_ENABLED = True
# 档位与确认值的依据见 DayT_v0644_SevenYearValidation.md（2019-2025 全市场）：
#   超额 = 卖出均价 − 年末价（恒等式，不是相关性）。
#   6 组档位跨年扫描，1.8/2.5 在胜率(76%)与均值(+6.0%)间平衡最好。
#   加 5% 回落确认后：7 年中 6 年改善、1 年持平，正年份 5/7 -> 6/7，
#   2025 从 -1.3% 转 +0.4%（同口径 800 标的/年对照）。
# 反面证据（同批数据实测）：
#   移动止损 12% 触发组均值 -5.05%、胜率 45%；年末强制清仓胜率降至 13%。
#   任何在低位卖出（止损/清仓）都在主动制造负超额。
LADDER_RUNGS = (
    (1.80, 1),    # 成本 x1.80 卖 1 手
    (2.50, 1),    # 成本 x2.50 卖 1 手
)

# 自适应档位：按标的日振幅中位数（近 20 日）选一组倍数。
# 分界值与倍数来自全市场拟合，切点按振幅四分位：(3.2%, 3.8%, 4.4%)。
# 设为 False 则始终用 LADDER_RUNGS。
LADDER_ADAPTIVE = True
LADDER_ADAPTIVE_TABLE = (
    (0.000, (1.47, 2.06)),   # 低波动
    (0.032, (1.52, 2.13)),   # 中低
    (0.038, (1.73, 2.42)),   # 中高
    (0.044, (2.61, 3.65)),   # 高波动
)
LADDER_MIN_LOT = 1

# 回落确认：价格首次到档位时只"武装"，等从持仓期高点回落该比例后才真正卖出。
# 依据（7 年全市场，200 标的/年）：直接到档位就卖的触发组均值 +6.52%，
# 加 5% 回落确认后 +9.25%，且 7 年逐年全部改善，没有一年变差。
# 机制解释：档位触发时往往还在上涨途中，等回落确认顶部已过，卖价更接近峰值。
# 与"超额 = 卖出均价 − 年末价"一致——提高卖出均价就是提高超额。
LADDER_CONFIRM_PULLBACK = 0.05

# ── L2: 日内反T（沿用 v0640 的成本准入，不放宽）──
# 实测本标的日内T为负期望，保留是为了"做T策略"的定义完整性。
INTRADAY_T_ENABLED = False
COST_MULTIPLE = 1.5
MINIMUM_NET_FRACTION = 0.002


def adaptive_rungs(amplitude, table=LADDER_ADAPTIVE_TABLE, enabled=LADDER_ADAPTIVE):
    """Pick rung multiples from the symbol's own daily amplitude.

    The excess of a ladder sale is identically (average sale price − year-end
    price), so the right rung is the one near where the symbol is likely to
    end up - not the highest reachable level. Amplitude is the observable proxy:
    its correlation with the year's max multiple is 0.677 (low-amplitude names
    median 1.47x, high-amplitude 2.61x).

    Table values are fitted on the full market and validated on a held-out half
    (31/32 positive excess). They are still an in-sample fit for *this* market
    regime; see DayT_v0644_OptimizationPoints.md.
    """
    if not enabled or not amplitude or amplitude <= 0:
        return tuple(rungs for rungs in LADDER_RUNGS)
    chosen = table[0][1]
    for threshold, multiples in table:
        if amplitude >= threshold:
            chosen = multiples
    return ((float(chosen[0]), 1), (float(chosen[1]), 1))


def ladder_rungs_for(cost_basis, shares, lot=100, rungs=LADDER_RUNGS,
                     fired=()):
    """Price levels and lot counts for the remaining base position.

    A rung is (price, lots). Levels come from the cost basis so they survive
    a restart without a stored peak, and they never move: a rung that has
    fired does not fire again, and a rung that has not fired does not chase
    price upward.
    """
    if not LADDER_ENABLED or not cost_basis or cost_basis <= 0:
        return []
    # Every rung keeps its own index for its whole life. Truncating the list to
    # the surviving lot count would shift or drop higher rungs: with 100 shares
    # left after rung#0 fired, a truncated list holds only rung#0, which is
    # already spent, so rung#1 can never fire. Instead each rung reports the
    # lots it may still take (0 once the position is exhausted).
    available_lots = max(0, int(shares) // int(lot))
    out = []
    fired = set(fired)
    for index, (multiple, lots) in enumerate(rungs):
        # A rung that already fired takes nothing, so its lot is offered to the
        # next unfired rung instead of being stranded on a spent level.
        take = 0 if index in fired else min(int(lots), available_lots)
        out.append((index, round(float(cost_basis) * float(multiple), 2), take))
        available_lots -= take
    return out


def rung_to_fire(price, cost_basis, shares, already_fired, lot=100,
                 rungs=LADDER_RUNGS):
    """The highest unfired rung price at or below market, or None.

    Taking the highest eligible rung matters when price gaps through several
    levels between two strategy checks: the position should be sold at the
    rung the market actually reached, not at a lower rung it also passed.
    """
    fire = None
    for index, level, lots in ladder_rungs_for(cost_basis, shares, lot, rungs,
                                               already_fired):
        if index in already_fired or lots <= 0:
            continue
        if price >= level:
            if fire is None or level > fire[1]:
                fire = (index, level, lots)
    return fire


def confirmed_rung(price, cost_basis, shares, already_fired, peak, armed,
                   confirm=LADDER_CONFIRM_PULLBACK, lot=100, rungs=LADDER_RUNGS):
    """Rung to sell now, honouring a pullback confirmation.

    A rung is only *armed* when price first reaches it; the sale happens once
    price retreats `confirm` from the running peak. Selling the instant the
    rung is touched sells into strength - the 7-year audit measured +6.52% for
    that versus +9.25% with a 5% confirmation, and the improvement held in all
    seven years individually.

    Returns (rung, new_armed). `new_armed` must be stored by the caller because
    arming survives across ticks.
    """
    armed = set(armed or ())
    for index, level, lots in ladder_rungs_for(cost_basis, shares, lot, rungs,
                                               already_fired):
        if index in already_fired or lots <= 0:
            continue
        if price >= level:
            armed.add(index)
    if not armed or peak <= 0:
        return None, armed
    if price > peak * (1.0 - confirm):
        return None, armed
    fire = None
    for index, level, lots in ladder_rungs_for(cost_basis, shares, lot, rungs,
                                               already_fired):
        if index not in armed or index in already_fired or lots <= 0:
            continue
        if fire is None or level > fire[1]:
            fire = (index, level, lots)
    return fire, armed


# ══════════════════════════════════════════════════════════
# 以下为 v0640 基础设施（连接/下单/风控/调度）；新增 L1 分批止盈
# ══════════════════════════════════════════════════════════

# 个股日线趋势分类；震荡/未知保持基准 0.15，不修改共享 config。
# Reuse the existing HS main-board v11 MA5/MA20 + ATR selection rules.
SEED_SELECTION_ENABLED = True
# Optional universe restriction; empty means all HS main-board A shares.
SEED_STOCK_POOL = ()
SEED_TOTAL_CASH_FRACTION = 0.50
SEED_SYMBOL_CASH_FRACTION = 0.20
SEED_MINIMUM_FREE_CASH = 15000
SEED_SYMBOL_ATR_FRACTION = 0.01
SEED_PORTFOLIO_ATR_FRACTION = 0.03
SEED_SCAN_SEC = 60.0
TRADE_PLAN_INTERVAL_SEC = 60.0

BUYBACK_TRIGGER_MULT_BULL = 0.15
BUYBACK_TRIGGER_MULT_BEAR = 0.20
BUYBACK_TRIGGER_MULT_SIDEWAYS = 0.15


def select_buyback_trigger_mult(signal):
    trend = (signal or {}).get('trend', '')
    if trend == 'bear':
        return BUYBACK_TRIGGER_MULT_BEAR
    if trend in ('weak_bull', 'strong_bull'):
        return BUYBACK_TRIGGER_MULT_BULL
    return BUYBACK_TRIGGER_MULT_SIDEWAYS


SHORT_NEW_ENTRY_CUTOFF = '14:20:00'
SHORT_CONFIRM_MIN_BARS = 2
SHORT_TRIGGER_BUFFER_PCT = 0.0015
SHORT_CONFIRM_MIN_PULLBACK_PCT = 0.0020
REENTRY_UP_UNITS_SCALE = 0.80

# ── 外层：持仓周期高水位 + 多票确认回场 ──
RISK_LAYER_ENABLED = True
RISK_ATR_PERIOD = 14
RISK_K_ATR = 3.0
RISK_MA_REENTRY = 20
RISK_MA_SLOPE_LOOKBACK = 5
RISK_BREAKOUT_LOOKBACK = 5
RISK_ENTRY_MIN_VOTES = 2
RISK_ENTRY_CONFIRM_DAYS = 2
RISK_DAILY_LOOKBACK = 280
REV_T_SELL_FRACTION = 0.60
PORTFOLIO_REFRESH_SEC = 60.0
DAILY_PLAN_TIME = '09:26:00'
PORTFOLIO_HEARTBEAT_SEC = 60.0
TRADING_CALENDAR_RETRY_SEC = 60.0
SCHEDULER_LAG_WARN_SEC = 5.0
POST_CLOSE_DATA_READY_TIME = '15:10:00'
CLOSE_RETRY_SEC = 60.0

import hashlib
from copy import deepcopy
import math
import os
import sys
import time as _time
import traceback as _traceback
from datetime import datetime

import numpy as np
import pandas as pd

_STRATEGY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REPOSITORY_ROOT = os.path.dirname(os.path.dirname(_STRATEGY_ROOT))
for _module_root in (_REPOSITORY_ROOT, _STRATEGY_ROOT):
    if _module_root not in sys.path:
        sys.path.insert(0, _module_root)

from core import config as cfg
from core.signals import compute_signal
from core.t_position_size import calculate_t_shares
from core.execution_book import ExecutionBook
from core.dayt_net_risk import (
    FeeEstimate, NetAttribution, first_admitted_price, minimum_admitted_shares,
    net_space_check, trading_seconds_between,
)
from core.dayt_seed_position import SeedPolicy, SeedPositionManager
from core.ma5_ma20_seed_selection import (
    SeedSelectionWorker, calculate_ma_candidate, is_main_board, _completed_rows,
)
from core.dayt_execution_safety import tick_timestamp, bounded_buy_limit
from Stragety.MiniQMT_Stragety.DayT.infra.execution_journal import ExecutionJournal
from core.atr_reentry import calculate_atr_reentry
from core.instrument_rules import round_price, rules_for_symbol
from Stragety.MiniQMT_Stragety.DayT.infra.logger import (
    FileLogger, set_logger, get_logger, _log, _log_file_only,
)
from Stragety.MiniQMT_Stragety.DayT.infra.connector import (
    MiniQMTConnector, MockContextInfo, MockPosition,
    get_trade_detail_data, order_shares, set_global_conn,
    _normalize_trade_date,
)

ACCOUNT = cfg.ACCOUNT
TRADE_LOT_SIZE = cfg.TRADE_LOT_SIZE
STATE_IDLE = cfg.STATE_IDLE
STATE_SPIKING = cfg.STATE_SPIKING
STATE_SOLD = cfg.STATE_SOLD
STATE_DIPPING = cfg.STATE_DIPPING
STATE_DONE = cfg.STATE_DONE
STATE_BT_DIPPING = cfg.STATE_BT_DIPPING
STATE_BT_BOUGHT = cfg.STATE_BT_BOUGHT
STATE_BT_SPIKING = cfg.STATE_BT_SPIKING
FILL_TIMEOUT_SEC = 8.0
TERMINAL_ORDER_STATUSES = (53, 54, 56, 57)
T_TARGET_VALUE = 40000.0
T_POSITION_FRACTION = 0.40
SYMBOL_LOT_OVERRIDES = {}
BUYBACK_TIGHTEN_TRADING_SECONDS = 30.0
# ── 有界风险：卖出腿的反向保护 ──
# 反T卖出后价格继续上涨时，原策略没有任何退出（EMERGENCY_BUYBACK/STOP_LOSS_PCT
# 在配置中存在但从未被读取），收益上界有限、风险下界无限。此处在价格自卖价
# 上涨到 ATR 的若干倍时强制认赔买回，把无界风险变成有界风险。
# 0 = 关闭（默认）。实测该退出在 601869 一年样本中是负贡献（见 .md），
# 且反T卖出在上行中缺少买回现金，止损本身往往无法执行。
# 保留代码路径以便在具备额外现金的账户上重新评估，但默认不启用。
SELL_LEG_ADVERSE_ATR_MULT = 0.0
SEED_MINIMUM_COVERAGE = 0.95
STOCK_FEES = FeeEstimate()
FUND_FEES = FeeEstimate(stock_sell_tax=0.0, stock_transfer_rate=0.0)



def short_confirmation_price(base_trigger, buffer_pct=SHORT_TRIGGER_BUFFER_PCT,
                             price_tick=0.01):
    """Fold the old extension into one confirmation line on the instrument grid."""
    base = float(base_trigger or 0.0)
    if not math.isfinite(base) or base <= 0:
        return 0.0
    if not math.isfinite(buffer_pct) or buffer_pct < 0:
        raise ValueError('SHORT_TRIGGER_BUFFER_PCT must be finite and nonnegative')
    return round_price(base * (1.0 + buffer_pct), price_tick, 'ceil')


def confirmed_short_reversal(trigger, peak, price, armed_bars,
                             minimum_bars=SHORT_CONFIRM_MIN_BARS,
                             minimum_pullback_pct=SHORT_CONFIRM_MIN_PULLBACK_PCT):
    if trigger <= 0 or peak <= 0 or price <= 0:
        return False
    if armed_bars < minimum_bars:
        return False
    return (peak >= trigger and
            (peak - price) / peak >= minimum_pullback_pct)


def calculate_execution_capacity(base_can_use, available_cash, price,
                                 max_daily_trades, lot_size=TRADE_LOT_SIZE):
    sellable_shares = max(0, int(base_can_use or 0))
    sellable_lots = sellable_shares // lot_size
    cash_lots = int(float(available_cash or 0) /
                    (float(price) * lot_size * 1.01)) if price and price > 0 else 0
    short_lots = min(sellable_lots, max_daily_trades)
    long_lots = min(cash_lots, sellable_lots, max_daily_trades)
    can_short = short_lots >= 1
    can_long = long_lots >= 1
    short_reason = '' if can_short else 'sellable {} sh < {} sh'.format(
        sellable_shares, lot_size)
    long_reasons = []
    if cash_lots < 1:
        long_reasons.append('insufficient cash for 1 lot')
    if sellable_lots < 1:
        long_reasons.append('T+1: sellable base shares {} sh < {} sh'.format(
            sellable_shares, lot_size))
    return {
        'short_lots': short_lots, 'long_lots': long_lots,
        'cash_lots': cash_lots, 'sellable_lots': sellable_lots,
        'can_short': can_short, 'can_long': can_long,
        'short_reason': short_reason, 'long_reason': '; '.join(long_reasons),
    }


def calculate_rev_t_sell_shares(base_can_use, lot_size=TRADE_LOT_SIZE,
                                fraction=REV_T_SELL_FRACTION):
    """Size one REV-T sale as a whole-lot fraction with a one-lot minimum."""
    sellable = max(0, int(base_can_use or 0))
    if lot_size <= 0:
        raise ValueError('lot_size must be greater than zero')
    if not math.isfinite(fraction) or not 0 < fraction <= 1:
        raise ValueError('fraction must be in (0, 1]')
    if sellable < lot_size:
        return 0
    fractional = int(sellable * fraction)
    whole_lots = fractional // lot_size * lot_size
    return min(sellable, max(lot_size, whole_lots))


def scale_reentry_signal(signal, price_tick=0.01):
    if not signal or signal.get('trigger_base') != 'CLOSE_FILL_ATR':
        return signal
    scale = float(REENTRY_UP_UNITS_SCALE)
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('REENTRY_UP_UNITS_SCALE must be finite and greater than zero')
    result = signal['reentry']
    raw = result.setdefault('unscaled_up_units', result['up_units'])
    units = raw * scale
    trigger_values = result['base'], result['atr_pct']
    base = trigger_values[0]
    atr_pct = trigger_values[1]
    trigger = round_price(base + max(base * atr_pct * units, price_tick), price_tick, 'ceil')
    result.update(up_units=units, up_units_scale=scale, sell_trigger=trigger)
    signal.update(sell_trigger=trigger, sell_trigger_raw=trigger,
                  atr_pct=atr_pct, trigger_units=units,
                  trigger_pct=atr_pct * units, sell_mult=units,
                  sell_mult_base=units)
    return signal


def resolve_signal_open(now_hms, tick_open, latest_complete_close):
    after_hours = now_hms < DAILY_PLAN_TIME or now_hms >= '15:00:00'
    latest_close = float(latest_complete_close or 0.0)
    if after_hours and latest_close > 0:
        return latest_close, 'AFTER-HOURS latest_complete_close'
    tick_price = float(tick_open or 0.0)
    if tick_price > 0:
        source = 'AUCTION_OPEN' if now_hms < '09:30:00' else 'TICK_OPEN'
        return tick_price, source
    return latest_close, 'LATEST_COMPLETE_CLOSE fallback'


def format_signal_base_source(source):
    source_labels = {
        'AFTER-HOURS latest_complete_close': 'latest complete close; after-hours',
        'TICK_OPEN': 'today open tick',
        'LATEST_COMPLETE_CLOSE fallback': 'latest complete close; tick-open fallback',
    }
    return source_labels.get(source, str(source or 'unknown'))


# ═══════════════════════════════════════════════════════════════════════════
#  外层：持仓周期高水位 + 多票确认回场
# ═══════════════════════════════════════════════════════════════════════════

def count_reentry_votes(close, ma20, previous_ma20, breakout_level):
    """Return the three named recovery votes and their count."""
    votes = {
        'above_ma20': bool(close > ma20),
        'ma20_rising': bool(ma20 > previous_ma20),
        'short_breakout': bool(close > breakout_level),
    }
    return votes, sum(int(value) for value in votes.values())


def replay_epoch_peak_risk(closes, highs, lows):
    """Replay the epoch-peak risk state from complete daily bars.

    Exit is a hard position-epoch trailing stop.  Re-entry is available only
    while flat and requires a configurable quorum for consecutive days.
    """
    try:
        close = np.asarray(closes, dtype=float)
        high = np.asarray(highs, dtype=float)
        low = np.asarray(lows, dtype=float)
    except (TypeError, ValueError):
        return None
    n = len(close)
    need = max(
        RISK_ATR_PERIOD,
        RISK_MA_REENTRY + RISK_MA_SLOPE_LOOKBACK,
        RISK_BREAKOUT_LOOKBACK + 1,
    )
    if (n < need or len(high) != n or len(low) != n or
            not (np.isfinite(close).all() and np.isfinite(high).all() and
                 np.isfinite(low).all())):
        return None
    if np.any(close <= 0) or np.any(high <= 0) or np.any(low <= 0):
        return None
    if not (1 <= RISK_ENTRY_MIN_VOTES <= 3):
        raise ValueError('RISK_ENTRY_MIN_VOTES must be between 1 and 3')
    if RISK_ENTRY_CONFIRM_DAYS < 1:
        raise ValueError('RISK_ENTRY_CONFIRM_DAYS must be at least 1')

    risk_on = True
    market_peak = float(close[0])
    position_peak = float(close[0])
    low_since_exit = 0.0
    confirmation_streak = 0
    flip_count = 0
    history = []

    warmup = max(
        RISK_ATR_PERIOD,
        RISK_MA_REENTRY + RISK_MA_SLOPE_LOOKBACK,
        RISK_BREAKOUT_LOOKBACK,
    )
    for i in range(n):
        current = float(close[i])
        market_peak = max(market_peak, current)
        if risk_on:
            position_peak = max(position_peak, current)
        if i < warmup:
            history.append({
                'risk_on': risk_on,
                'close': current,
                'market_peak': market_peak,
                'position_peak': position_peak,
                'atr': 0.0,
                'ma20': 0.0,
                'previous_ma20': 0.0,
                'breakout_level': 0.0,
                'stop': 0.0,
                'exit_signal': False,
                'entry_signal': False,
                'entry_votes': {},
                'entry_vote_count': 0,
                'entry_confirmation_streak': confirmation_streak,
                'transition': '',
            })
            continue

        atr = float((high[i - RISK_ATR_PERIOD + 1:i + 1] -
                     low[i - RISK_ATR_PERIOD + 1:i + 1]).mean())
        ma20 = float(close[i - RISK_MA_REENTRY + 1:i + 1].mean())
        previous_end = i - RISK_MA_SLOPE_LOOKBACK
        previous_ma20 = float(
            close[previous_end - RISK_MA_REENTRY + 1:previous_end + 1].mean())
        breakout_level = float(
            close[i - RISK_BREAKOUT_LOOKBACK:i].max())
        vote_result = count_reentry_votes(
            current, ma20, previous_ma20, breakout_level)
        votes = vote_result[0]
        vote_count = vote_result[1]
        stop = position_peak - RISK_K_ATR * atr
        exit_signal = bool(risk_on and current < stop)
        entry_signal = False
        transition = ''
        reported_confirmation_streak = confirmation_streak

        if risk_on and exit_signal:
            risk_on = False
            low_since_exit = current
            confirmation_streak = 0
            flip_count += 1
            transition = 'EXIT'
        elif not risk_on:
            low_since_exit = (current if low_since_exit <= 0 else
                              min(low_since_exit, current))
            if vote_count >= RISK_ENTRY_MIN_VOTES:
                confirmation_streak += 1
            else:
                confirmation_streak = 0
            reported_confirmation_streak = confirmation_streak
            entry_signal = confirmation_streak >= RISK_ENTRY_CONFIRM_DAYS
            if entry_signal:
                risk_on = True
                position_peak = current
                low_since_exit = 0.0
                confirmation_streak = 0
                flip_count += 1
                transition = 'REENTRY'
                stop = position_peak - RISK_K_ATR * atr

        history.append({
            'risk_on': risk_on,
            'close': current,
            'market_peak': market_peak,
            'position_peak': position_peak,
            'atr': atr,
            'ma20': ma20,
            'previous_ma20': previous_ma20,
            'breakout_level': breakout_level,
            'stop': stop,
            'exit_signal': exit_signal,
            'entry_signal': entry_signal,
            'entry_votes': votes,
            'entry_vote_count': vote_count,
            'entry_confirmation_streak': reported_confirmation_streak,
            'transition': transition,
        })

    last = history[-1]
    if last['transition'] == 'EXIT':
        reason = 'EXIT: close {:.2f} < epoch stop {:.2f}'.format(
            last['close'], last['stop'])
    elif last['transition'] == 'REENTRY':
        reason = 'REENTRY: quorum {}/3 confirmed; epoch peak reset {:.2f}'.format(
            last['entry_vote_count'], last['position_peak'])
    elif last['risk_on']:
        reason = 'RISK-ON: epoch stop {:.2f}'.format(last['stop'])
    else:
        reason = 'RISK-OFF: reentry votes {}/3, confirmation {}/{}'.format(
            last['entry_vote_count'], last['entry_confirmation_streak'],
            RISK_ENTRY_CONFIRM_DAYS)
    return {
        'risk_on': last['risk_on'],
        'exit_signal': last['exit_signal'],
        'entry_signal': last['entry_signal'],
        'position_peak': last['position_peak'],
        'market_peak': last['market_peak'],
        'atr': last['atr'],
        'ma20': last['ma20'],
        'previous_ma20': last['previous_ma20'],
        'breakout_level': last['breakout_level'],
        'stop': last['stop'],
        'daily_close': last['close'],
        'entry_votes': last['entry_votes'],
        'entry_vote_count': last['entry_vote_count'],
        'entry_confirmation_streak': last['entry_confirmation_streak'],
        'flip_count': flip_count,
        'reason': reason,
        'history': history,
    }


class StrategyRunner:
    """One symbol, one position, one state machine. No forced liquidation."""

    def __init__(self, portfolio, stock_qmt, stock_name=''):
        self.portfolio = portfolio
        self.stock_qmt = stock_qmt
        self.stock_code = stock_qmt.split('.')[0]
        self.stock_name = stock_name or stock_qmt
        self.instrument_rules = rules_for_symbol(stock_qmt)
        self.price_tick = self.instrument_rules.price_tick
        self.price_decimals = self.instrument_rules.price_decimals
        self.trade_lot = SYMBOL_LOT_OVERRIDES.get(
            stock_qmt, self.instrument_rules.lot_size)
        self.version = 'v0645'
        self.conn = SymbolConnector(portfolio.conn, stock_qmt)
        self.ctx = MockContextInfo(self.conn)
        self.st = self.ctx.st
        self.dry_run = portfolio.dry_run
        self._running = True
        self._last_heartbeat = 0.0
        self.total_t_days = 0
        self.total_pnl = 0.0
        self.execution_book = ExecutionBook()
        self.fee_estimate = FUND_FEES if self.instrument_rules.kind == 'FUND' else STOCK_FEES
        self.net_attribution = NetAttribution(self.instrument_rules.kind == 'FUND', self.fee_estimate)
        self._cycle_opened_at = None
        self._execution_price = None
        self._submitted_order_id = None
        self._fill_results = {}
        self._position_refresh_failed = False
        self._last_processed_tick = None
        self._last_buyback_price = 0.0
        self._last_cycle_gross = 0.0
        self._last_executed_order = None
        self._market_closed_logged_date = ''
        self._last_tick_guard_log = 0.0
        self._last_tick_guard_reason = ''
        self._last_close_attempt = 0.0

    def _log(self, message):
        _log('[{}]{}'.format(self.stock_code, message))

    def _file_log(self, message):
        _log_file_only('[{}]{}'.format(self.stock_code, message))

    def _price(self, value, direction='nearest'):
        return round_price(value, self.price_tick, direction)

    def _fmt(self, template, *args, **kwargs):
        price_slot = 'Y{:.%df}' % self.price_decimals
        return template.replace('Y{:.2f}', price_slot).format(*args, **kwargs)

    def _log_instrument_rules(self):
        same_day = self.instrument_rules.same_day_auction_sell
        settlement = 'CONFIRMED-AUCTION-T0' if same_day is True else (
            'STOCK-T1' if same_day is False else 'UNCLASSIFIED-FUND')
        self._log('[INSTRUMENT] kind={} tick={} lot={} settlement={}; '
                  'broker sellable quantity is authoritative'.format(
                      self.instrument_rules.kind,
                      format(self.price_tick, '.{}f'.format(self.price_decimals)),
                      self.trade_lot, settlement))

    def has_open_legs(self):
        return (any(self.execution_book.legs.values()) or
                bool(self.st.get('short_legs') or self.st.get('long_legs')) or
                self.st.get('fstate') in (STATE_SOLD, STATE_DIPPING,
                                          STATE_BT_BOUGHT, STATE_BT_SPIKING))

    def _init_state(self):
        init_attempts = int(self.st.get('init_attempts', 0) or 0)
        last_init_time = float(self.st.get('last_init_time', 0.0) or 0.0)
        self.st.update({
            'daily_signal': None, 'base_shares': 0, 'base_can_use': 0,
            'ladder_fired': [], 'ladder_anchor': 0.0, 'ladder_sold_total': 0,
            'ladder_peak': 0.0, 'ladder_armed': [],
            'base_cost': 0.0, 'entry_price': 0.0, 'fstate': STATE_IDLE,
            'peak_price': 0.0, 'dip_price': 0.0,
            'sell_fill_price': 0.0, 'buyback_target': 0.0,
            'buyback_target_pct': 0.0, 'buyback_trigger_mult': None, 'day_pnl': 0.0,
            'buyback_tightened': False,
            'total_t_days': self.total_t_days, 'total_pnl': self.total_pnl,
            'trade_date': '', 'initialized': False,
            'init_attempts': init_attempts, 'last_init_time': last_init_time,
            'state_enter_time': '', 'sell_elapsed_bars': 0,
            'locked': False, 'lock_reason': '', 'lock_since': '',
            'short_arm_bars': 0, 'short_arm_trigger': 0.0,
            'next_t_cycle': 0, 'short_legs': [], 'long_legs': [],
            'reentry_pending': None, 'reentry_history': None,
            'bt_dip_price': 0.0, 'bt_buy_trigger': 0.0,
            'bt_buy_fill_price': 0.0, 'bt_sellback_target': 0.0,
            'bt_max_trail': 0.0, 'bt_sell_peak_price': 0.0,
            'do_short': False, 'do_long': False,
            'short_reason': '', 'long_reason': '',
            'short_signal_allowed': False, 'short_signal_reason': '',
            'avail_cash': 0.0, 'pos_value': 0.0, 'pos_pct': 0.0,
            'short_lots': 0, 'long_lots': 0,
            'trade_count_short': 0, 'trade_count_long': 0,
            'rev_t_sell_fills': 0, 'admission_veto': None, 'leg_carried_in': False,
            '_market_open_logged': False, '_post_market_printed': False,
            '_sell_trigger_hit_key': '',
            '_incomplete_signal_logged': False,
            # ── 外层：周期高水位 + 多票回场 ──
            'risk_on': True, 'risk_ready': False, 'risk_reason': '',
            'risk_switch_done': '', 'risk_atr': 0.0,
            'risk_position_peak': 0.0, 'risk_market_peak': 0.0,
            'risk_ma20': 0.0, 'risk_daily_close': 0.0, 'risk_asof': '',
            'risk_exit_signal': False, 'risk_entry_signal': False,
            'risk_entry_votes': {}, 'risk_entry_vote_count': 0,
            'risk_entry_confirmation_streak': 0,
            'risk_breakout_level': 0.0, 'risk_previous_ma20': 0.0,
            'risk_transition_status': 'OBSERVE-ONLY',
            '_prev_risk_on': None, '_risk_flip_count': 0,
        })

    def _lock_all_trading(self, reason):
        self.st['daily_signal'] = {}
        self.st['do_short'] = False
        self.st['do_long'] = False
        self.st['initialized'] = False
        self.st['locked'] = True
        self.st['lock_reason'] = reason
        self.st['lock_since'] = cfg.now_hms()
        self._log('[TRADE-LOCK] {}; all trading disabled'.format(reason))

    def _buyback_trigger_mult(self, signal=None):
        if signal is not None:
            return select_buyback_trigger_mult(signal)
        locked = self.st.get('buyback_trigger_mult')
        if self.has_open_legs() and locked is not None:
            return locked
        return select_buyback_trigger_mult(self.st.get('daily_signal'))

    def _new_leg_block_reason(self):
        if self.portfolio.manual_review or self.portfolio.position_reconcile_required:
            return 'manual residual review / position reconciliation required'
        if self.portfolio.order_uncertain or self.portfolio.seed.pending:
            return 'account order outcome uncertain'
        if self.st.get('reentry_pending'):
            return 'next-T awaiting confirmed closing price / valid ATR history'
        if self.st.get('locked', False):
            return self.st.get('lock_reason', 'strategy locked')
        # One leg at a time: stacking REV-T sells against the same base holding
        # turns an unclosed leg into a de-facto short of the base position.
        # Replay 20260528->0529 sold 200->100 then 100->0 on two unclosed sells.
        open_legs = self._leg_shares(self.st.get('short_legs') or [])
        open_legs += self._leg_shares(self.st.get('long_legs') or [])
        if open_legs:
            return 'unclosed leg of {} sh already open'.format(open_legs)
        return ''

    # ═══ 外层：周期高水位 + 多票回场 ═══

    def _load_risk_daily(self, today, tick_data, last_close, snapshot=None):
        if snapshot is None:
            self.conn.refresh_daily_cache()
            try:
                snapshot = self.conn.load_daily_snapshot(
                    RISK_DAILY_LOOKBACK, today=today,
                    tick_last_close=last_close,
                    tick_time=tick_data.get('timetag') or tick_data.get('time'),
                    retries=1, retry_delay=0.0)
            except Exception as error:
                self._log('[RISK-DAILY] {}'.format(error))
                return None
        if not snapshot:
            return None
        frame = snapshot.get('adjusted')
        if frame is None:
            frame = snapshot.get('raw')
        need = max(
            RISK_ATR_PERIOD,
            RISK_MA_REENTRY + RISK_MA_SLOPE_LOOKBACK,
            RISK_BREAKOUT_LOOKBACK + 1,
        )
        if frame is None or len(frame) < need:
            return None
        return frame

    def _update_risk_switch(self, today, tick_data, last_close, snapshot=None):
        st = self.st
        if not RISK_LAYER_ENABLED:
            st.update({'risk_ready': True, 'risk_on': True,
                       'risk_reason': 'LAYER-DISABLED'})
            return
        frame = self._load_risk_daily(
            today, tick_data, last_close, snapshot=snapshot)
        if frame is None:
            st.update({'risk_ready': False,
                       'risk_reason': 'DATA-UNAVAILABLE; observation unavailable'})
            self._log('[RISK-OBSERVE] 日线不可用；不影响内层交易')
            return

        result = replay_epoch_peak_risk(
            frame['close'].tolist(), frame['high'].tolist(), frame['low'].tolist())
        if result is None:
            st.update({'risk_ready': False,
                       'risk_reason': 'INSUFFICIENT DATA; observation unavailable'})
            return

        st.update({
            'risk_ready': True,
            'risk_on': result['risk_on'],
            'risk_reason': result['reason'],
            'risk_atr': result['atr'],
            'risk_position_peak': result['position_peak'],
            'risk_market_peak': result['market_peak'],
            'risk_ma20': result['ma20'],
            'risk_previous_ma20': result['previous_ma20'],
            'risk_breakout_level': result['breakout_level'],
            'risk_daily_close': result['daily_close'],
            'risk_asof': str(frame.index[-1]),
            'risk_exit_signal': result['exit_signal'],
            'risk_entry_signal': result['entry_signal'],
            'risk_entry_votes': result['entry_votes'],
            'risk_entry_vote_count': result['entry_vote_count'],
            'risk_entry_confirmation_streak': result['entry_confirmation_streak'],
            '_risk_flip_count': result['flip_count'],
        })

    def _apply_risk_switch(self, price):
        """Record the outer signal without allowing it to affect live trading."""
        st = self.st
        st['risk_transition_status'] = 'OBSERVE-ONLY'
        self._log('[RISK-OBSERVE] {} | no order, no position change, '
                  'inner strategy remains enabled'.format(
                      st.get('risk_reason', 'data unavailable')))
        return True

    # ═══ 每日初始化 ═══

    def _reset_previous_day(self, today):
        """Roll the daily clock while carrying any unclosed leg forward.

        v0639 called `_init_state()` here, which blanks `short_legs`/`long_legs`.
        An unclosed leg then vanished from memory: it could not be bought back,
        did not block a new leg, and a second sell could take the base holding
        to zero (replay 20260528->0529: 200 -> 100 -> 0). The leg's economics
        are the broker's reality, so they survive the day boundary.
        """
        previous_date = self.st.get('trade_date', '')
        if previous_date == today:
            return
        carried_short = list(self.st.get('short_legs') or [])
        carried_long = list(self.st.get('long_legs') or [])
        carried = dict(
            sell_fill_price=self.st.get('sell_fill_price', 0.0),
            buyback_target=self.st.get('buyback_target', 0.0),
            buyback_target_pct=self.st.get('buyback_target_pct', 0.0),
            buyback_trigger_mult=self.st.get('buyback_trigger_mult'),
            buyback_tightened=self.st.get('buyback_tightened', False),
            bt_buy_fill_price=self.st.get('bt_buy_fill_price', 0.0),
            bt_sellback_target=self.st.get('bt_sellback_target', 0.0),
            # L1 ladder state is a position decision taken once per rung; it
            # must survive the day rollover or it re-anchors and re-fires daily.
            ladder_anchor=self.st.get('ladder_anchor', 0.0),
            ladder_fired=list(self.st.get('ladder_fired') or []),
            ladder_sold_total=int(self.st.get('ladder_sold_total', 0) or 0),
            ladder_peak=float(self.st.get('ladder_peak', 0) or 0),
            ladder_armed=list(self.st.get('ladder_armed') or []),
        )
        if carried_short or carried_long:
            self._log('[DAILY-LEG-RESET] old_date={} new_date={} short={} long={}; '
                      'carrying unclosed legs across the day boundary'.format(
                          previous_date, today, carried_short, carried_long))
        self.execution_book = ExecutionBook()
        self._execution_price = None
        self._submitted_order_id = None
        self._last_buyback_price = 0.0
        self._last_cycle_gross = 0.0
        self._last_executed_order = None
        self._init_state()
        self.st['trade_date'] = today
        self.st['init_attempts'] = 0
        self.st['last_init_time'] = 0.0
        # L1 ladder survives the rollover unconditionally: it is a property of
        # the position, not of a T leg, so it must not depend on leg carry.
        self.st['ladder_anchor'] = carried['ladder_anchor']
        self.st['ladder_fired'] = carried['ladder_fired']
        self.st['ladder_sold_total'] = carried['ladder_sold_total']
        self.st['ladder_peak'] = carried['ladder_peak']
        self.st['ladder_armed'] = carried['ladder_armed']
        if carried_short or carried_long:
            self.st.update(carried)
            self.st['short_legs'] = carried_short
            self.st['long_legs'] = carried_long
            for price, shares in carried_short:
                self.execution_book.legs.setdefault('SHORT', []).append((price, shares))
            for price, shares in carried_long:
                self.execution_book.legs.setdefault('LONG', []).append((price, shares))
            self.st['fstate'] = (STATE_SOLD if carried_short else STATE_BT_BOUGHT)
            self.st['leg_carried_in'] = True
            self._log('[DAILY-LEG-CARRY] fstate={} short={} sh long={} sh; '
                      'leg remains open and blocks new legs until closed'.format(
                          self.st['fstate'],
                          self._leg_shares(carried_short), self._leg_shares(carried_long)))

    def _daily_init(self):
        today = datetime.now().strftime('%Y%m%d')
        if (self.st.get('trade_date', '') == today and
                self.st.get('initialized', False)):
            self._refresh_position()
            return
        previous_date = self.st.get('trade_date', '')
        # A carried leg must not deadlock initialization: buyback needs a live
        # signal, so blocking reinit while a leg is open would keep that leg open
        # forever (v0639's carry path hit exactly this and never reached buyback).
        # New legs are still blocked by `_new_leg_block_reason`, which is the
        # correct place to enforce one-leg-at-a-time.
        if (previous_date == today and self.has_open_legs()
                and not self.st.get('leg_carried_in')):
            self._lock_all_trading('current trading-day T leg still open; reinit blocked')
            return
        # `_reset_previous_day` already re-initializes and restores carried legs.
        # Re-initializing here would blank them again (the 200->100->0 path).
        self._reset_previous_day(today)
        self.st['trade_date'] = today

        tick_data = self.ctx.get_full_tick([self.stock_qmt]).get(self.stock_qmt, {})
        today_open = float(tick_data.get('open', 0) or 0)
        curr_price_now = float(tick_data.get('lastPrice', 0) or 0)
        last_close = float(tick_data.get('lastClose', 0) or 0)

        self.conn.refresh_daily_cache()
        snapshot_length = max(RISK_DAILY_LOOKBACK, cfg.HIST_DATA_LEN)
        snapshot = self.conn.load_daily_snapshot(
            snapshot_length, today=today, tick_last_close=last_close,
            tick_time=tick_data.get('timetag') or tick_data.get('time'),
            retries=1, retry_delay=0.0)
        if snapshot is None:
            self.st.update({
                'risk_ready': False,
                'risk_reason': 'DATA-UNAVAILABLE; observation unavailable',
            })
            self._refresh_position()
            self._lock_all_trading('daily data unavailable or stale')
            return
        self._update_risk_switch(
            today, tick_data, last_close, snapshot=snapshot)

        hist = snapshot['adjusted'].tail(cfg.HIST_DATA_LEN)
        if len(hist) < 60:
            self._lock_all_trading('complete daily bars {} < 60'.format(len(hist)))
            return
        self.st['reentry_history'] = hist.copy()

        self._refresh_position()
        if self.st.get('entry_price', 0) == 0.0:
            self.st['entry_price'] = self.st.get('base_cost', 0.0)
        base_shares = self.st.get('base_shares', 0)
        base_can_use = self.st.get('base_can_use', 0)

        opens_list = hist['open'].astype(float).tolist()
        highs_list = hist['high'].astype(float).tolist()
        lows_list = hist['low'].astype(float).tolist()
        closes_list = hist['close'].astype(float).tolist()
        volume_list = hist['volume'].astype(float).tolist()
        latest_complete_close = float(snapshot['raw'].iloc[-1]['close'])
        open_result = resolve_signal_open(
            cfg.now_hms(), today_open, latest_complete_close)
        signal_open = open_result[0]
        signal_open_source = open_result[1]

        signal = compute_signal(
            opens_list, highs_list, lows_list, closes_list, volume_list,
            yesterday_close=last_close, today_open=signal_open, price_tick=self.price_tick)
        if signal is None:
            self._lock_all_trading('compute_signal returned None')
            return

        signal['open_price_source'] = signal_open_source
        signal['plan_price'] = curr_price_now
        signal['plan_tick_time'] = tick_data.get('timetag') or tick_data.get('time')

        previous10_volumes = volume_list[-11:-1] if len(volume_list) >= 11 else []
        volume_avg10 = (sum(previous10_volumes) / len(previous10_volumes)
                        if previous10_volumes else 0.0)
        signal['volume_avg10'] = volume_avg10
        signal['volume_ratio10'] = (signal['volume_current'] / volume_avg10
                                    if volume_avg10 > 0 else None)
        signal['volume_baseline_count10'] = len(previous10_volumes)

        open_price = signal['open_price']
        account = get_trade_detail_data(ACCOUNT, 'STOCK', 'ACCOUNT')
        avail_cash = account[0].m_dAvailable if account else 0.0
        if curr_price_now <= 0:
            curr_price_now = open_price
        total_asset = account[0].m_dBalance if account else 0.0
        pos_value = base_shares * curr_price_now
        pos_pct = pos_value / total_asset * 100 if total_asset > 0 else 0.0
        capacity = calculate_execution_capacity(
            base_can_use, avail_cash, curr_price_now,
            cfg.MAX_DAILY_TRADES, self.trade_lot)

        risk_on = bool(self.st.get('risk_on', True))
        signal['short_signal_allowed'] = signal['do_short']
        signal['short_signal_reason'] = signal.get('blocked_reason', '')
        signal['risk_on'] = risk_on
        do_short = signal['do_short'] and capacity['can_short']
        if not signal['do_short']:
            short_reason = signal.get('blocked_reason', 'signal blocked')
        elif not capacity['can_short']:
            short_reason = capacity['short_reason']
        else:
            short_reason = ''
        do_long = capacity['can_long']
        long_reason = capacity['long_reason'] if not do_long else ''

        buy_trigger_floor = self._price(open_price * (1.0 - cfg.BUY_TRIGGER_PCT))
        buy_trigger_trail = self._price(curr_price_now * (1.0 - cfg.BUY_TRIGGER_TRAIL))
        buy_trigger = max(buy_trigger_floor, buy_trigger_trail)

        signal['do_short'] = do_short
        signal['short_reason'] = short_reason
        signal['buy_trigger'] = buy_trigger
        signal['buy_trigger_floor'] = buy_trigger_floor
        signal['buy_trigger_trail'] = buy_trigger_trail
        signal['buy_trigger_max_trail'] = buy_trigger_trail
        signal['sellback_target_hint'] = self._price(
            buy_trigger * (1.0 + cfg.SELLBACK_RISE_PCT))

        self.st['daily_signal'] = signal
        if not INTRADAY_T_ENABLED:
            do_short = do_long = False
        self.st['do_short'] = do_short
        self.st['do_long'] = do_long
        self.st['short_reason'] = short_reason
        self.st['long_reason'] = long_reason
        self.st['short_lots'] = capacity['short_lots']
        self.st['long_lots'] = capacity['long_lots']
        self.st['pos_value'] = pos_value
        self.st['pos_pct'] = pos_pct
        self.st['avail_cash'] = avail_cash
        self.st['trade_count_short'] = 0
        self.st['trade_count_long'] = 0
        # A carried leg owns the buyback state machine: its fill price and target
        # are the contract with the broker, not a recomputation of today's signal.
        # Blanking them here is what let a carried leg sit unmanaged in v0639.
        if not (self.st.get('short_legs') or self.st.get('long_legs')):
            self.st['fstate'] = STATE_IDLE
            for key in ('peak_price', 'dip_price', 'sell_fill_price',
                        'buyback_target', 'buyback_target_pct', 'bt_dip_price',
                        'bt_buy_trigger', 'bt_buy_fill_price', 'bt_sellback_target',
                        'bt_sell_peak_price'):
                self.st[key] = 0.0
        else:
            self.st['peak_price'] = 0.0
            self.st['dip_price'] = 0.0
            self.st['bt_dip_price'] = self.st.get('bt_dip_price', 0.0)
        self.st['bt_max_trail'] = buy_trigger_trail
        self.st['day_pnl'] = 0.0
        self.st['state_enter_time'] = cfg.now_hms()
        self.st['sell_elapsed_bars'] = 0
        self.st['buyback_tightened'] = False
        self.st['locked'] = False
        self.st['lock_reason'] = ''
        self.st['lock_since'] = ''
        self.st['_market_open_logged'] = False
        self.st['initialized'] = True

    def _refresh_position(self):
        try:
            # Query directly: the legacy wrapper converts RPC failures to [].
            positions = self.conn.trader.query_stock_positions(self.conn._account_obj)
            if positions is None:
                raise RuntimeError('position query returned None')
            snapshot = dict(base_shares=0, base_can_use=0, base_cost=0.0)
            for row in positions:
                pos = MockPosition(row)
                if pos.m_strInstrumentID == self.stock_code:
                    snapshot = dict(base_shares=pos.m_nVolume,
                                    base_can_use=pos.m_nCanUseVolume,
                                    base_cost=pos.m_dOpenPrice)
            # Shares already taken off by the ladder are not T inventory. The
            # broker reports the whole position; subtracting the laddered total
            # keeps the T engine from buying a rung back on the next dip.
            laddered = int(self.st.get('ladder_sold_total', 0) or 0)
            if laddered:
                snapshot['base_can_use'] = max(0, snapshot['base_can_use'] - laddered)
            self.st.update(snapshot)
        except Exception as error:
            self._position_refresh_failed = True
            self.portfolio.position_reconcile_required.add(self.stock_qmt)
            self._safe_execution_log('[POSITION-RECONCILE] snapshot retained; ' + str(error))
            return False
        self._position_refresh_failed = False
        self.portfolio.position_reconcile_required.discard(self.stock_qmt)
        return True

    def _refresh_capacity(self):
        st = self.st
        signal = st.get('daily_signal') or {}
        if not signal:
            return
        if self._refresh_position() is False:
            return
        price = self._cur_price()
        cash = max(0.0, self._available_cash())
        reserved = self._leg_shares(st.get('long_legs', []))
        free = max(0, st.get('base_can_use', 0) - reserved)
        cap = calculate_execution_capacity(
            free, cash, price, cfg.MAX_DAILY_TRADES, self.trade_lot)
        allowed = bool(signal.get('short_signal_allowed',
                                  signal.get('do_short', False)))
        short = (allowed and cap['can_short'] and
                 st.get('trade_count_short', 0) < cfg.MAX_DAILY_TRADES)
        long = (cap['can_long'] and
                st.get('trade_count_long', 0) < cfg.MAX_DAILY_TRADES)
        changed = (short, long) != (st.get('do_short'), st.get('do_long'))
        st['do_short'] = short
        st['do_long'] = long
        st['long_reason'] = cap['long_reason']
        st['avail_cash'] = cash
        reason = (signal.get('short_reason', '')
                  if not allowed else cap['short_reason'])
        signal['do_short'] = short
        signal['short_reason'] = reason
        st['short_reason'] = reason
        if changed:
            self._log(self._fmt('[CAPACITY] sellable={} reserved={} free={} cash=Y{:.2f} '
                      'REV={} FWD={} | {} {}',
                          st.get('base_can_use', 0), reserved, free, cash,
                          short, long, reason, cap['long_reason']))

    def _cur_price(self):
        tick = self.ctx.get_full_tick([self.stock_qmt])
        price = tick.get(self.stock_qmt, {}).get('lastPrice', 0)
        if price <= 0:
            price = self.st.get('daily_signal', {}).get('open_price', 0)
        return price

    def _available_cash(self):
        account = get_trade_detail_data(ACCOUNT, 'STOCK', 'ACCOUNT')
        cash = account[0].m_dAvailable if account else 0.0
        return max(0.0, cash - self.portfolio.reserved_cash(exclude=self.stock_qmt))

    def _paired_long_capacity(self, price):
        self._refresh_position()
        reserved = self._leg_shares(self.st.get('long_legs', []))
        sellable = max(0, int(self.st.get('base_can_use', 0) or 0))
        pairing_shares = max(0, sellable - reserved)
        capacity = calculate_execution_capacity(
            pairing_shares, self._available_cash(), price, 1, self.trade_lot)
        capacity['reserved_long_shares'] = reserved
        capacity['pairing_shares'] = pairing_shares
        if pairing_shares < self.trade_lot:
            capacity['long_reason'] = (
                'T+1 sellable base shares pairing capacity {} sh '
                '(sellable {} - reserved {}) < {} sh'
                .format(pairing_shares, sellable, reserved, self.trade_lot))
        return capacity

    def _clamp_sell_shares(self, planned):
        if self._refresh_position() is False:
            return 0
        return int(min(planned, self.st.get('base_can_use', 0)))

    def _clamp_buy_shares(self, planned, price):
        if price <= 0:
            price = self._cur_price()
        avail = self._available_cash()
        if not all(math.isfinite(v) for v in (price, avail)) or price <= 0:
            return 0
        low = 0
        high = max(0, int(planned))
        while low < high:
            quantity = (low + high + 1) // 2
            cost = price * quantity * 1.001 + self.fee_estimate.fee(
                price, quantity, 'BUY', self.instrument_rules.kind == 'FUND')
            if cost <= avail:
                low = quantity
            else:
                high = quantity - 1
        return low

    def _leg_shares(self, legs):
        return sum(s for _, s in legs)

    def _leg_avg_price(self, legs):
        sh = self._leg_shares(legs)
        return sum(p * s for p, s in legs) / sh if sh > 0 else 0.0

    def _rev_t_sell_fraction(self):
        """First confirmed sale uses 60%; later sales use remaining whole lots."""
        return (REV_T_SELL_FRACTION if self.st.get('rev_t_sell_fills', 0) == 0
                else 1.0)

    def _new_t_shares(self, price, side):
        capacity = self._paired_long_capacity(price)
        if side == 'SELL':
            planned = calculate_rev_t_sell_shares(
                capacity['pairing_shares'], self.trade_lot, self._rev_t_sell_fraction())
        else:
            own_reserve = (self.portfolio.reserved_cash(exclude='') -
                           self.portfolio.reserved_cash(exclude=self.stock_qmt))
            cash = max(0.0, self._available_cash() - own_reserve)
            planned = calculate_t_shares(float(price), capacity['pairing_shares'],
                self.trade_lot, T_TARGET_VALUE, T_POSITION_FRACTION, cash)
        return planned

    def _elapsed_cycle_seconds(self, now=None):
        if self._cycle_opened_at is None:
            return 0.0
        return trading_seconds_between(self._cycle_opened_at, now or datetime.now())

    def _admission_exit_price(self, price, side, signal=None):
        """Modelled exit for one new leg.

        SELL grades the tighter buyback target (not the optimistic raw one):
        a sell that only clears costs at the untouched daily target but fails
        the 30-second tightened target is a loss waiting on a timer.
        """
        signal = (self.st.get('daily_signal') or {}) if signal is None else signal
        if side == 'SELL':
            fraction = float(signal.get('atr_pct', 0)) * self._buyback_trigger_mult(signal)
            touch = self._price(price * (1 - fraction * cfg.BUYBACK_TIGHTEN_MULT), 'ceil')
            return self._price(touch * (1 + cfg.BOUNCE_PCT), 'ceil')
        target = self._price(price * (1 + cfg.SELLBACK_RISE_PCT))
        return self._price(target * (1 - cfg.PULLBACK_PCT), 'floor')

    def _admission(self, shares, price, side, signal=None):
        """Pure admission decision for one new leg; no logging, no state, no orders."""
        fund = self.instrument_rules.kind == 'FUND'
        exit_price = self._admission_exit_price(price, side, signal)
        result = net_space_check(price, exit_price, shares, side, self.fee_estimate, fund)
        result['entry'] = price
        result['exit_price'] = exit_price
        return result

    def _admission_veto_key(self, shares, side):
        """Setup identity the verdict depends on, excluding price.

        Price is deliberately absent: it moves every tick, so including it would
        re-open the gate on every oscillation and reproduce the spin. Price
        re-entry is governed by the stored clearing price instead.
        """
        st = self.st
        signal = st.get('daily_signal') or {}
        return (st.get('trade_date', ''), side, int(shares),
                round(float(signal.get('atr_pct', 0) or 0), 6),
                str(signal.get('trend', '')),
                round(float(self._buyback_trigger_mult(signal) or 0), 6),
                self.instrument_rules.kind)

    def _admission_veto(self, shares, price, side):
        """True while this setup is known inadmissible and nothing material changed."""
        veto = self.st.get('admission_veto')
        if not veto or veto.get('key') != self._admission_veto_key(shares, side):
            return False
        clear_price = veto.get('clear_price')
        if clear_price is not None:
            # Re-open only when the price itself has reached the clearing level.
            return price < clear_price
        return True

    def _admission_hint(self, shares, price, side):
        """Smallest clearing size and nearest clearing price, computed once per veto.

        Both remedies are searched within what the account can actually do:
        a size above the sellable/cash ceiling is not a remedy, and a price
        outside the scanned grid is reported as unreachable rather than invented.
        """
        fund = self.instrument_rules.kind == 'FUND'
        exit_price = self._admission_exit_price(price, side)
        if side == 'SELL':
            ceiling = int(self.st.get('base_can_use', 0) or 0)
        else:
            cash = max(0.0, self._available_cash())
            ceiling = int(cash / (price * 1.01)) if price > 0 else 0
        feasible = minimum_admitted_shares(
            price, exit_price, side, self.fee_estimate, lot=self.trade_lot,
            max_shares=ceiling, fund=fund)
        price_hint = first_admitted_price(
            price, lambda p: self._admission_exit_price(p, side), shares, side,
            self.fee_estimate, self.price_tick, fund=fund)
        return feasible, price_hint

    def _log_admission_veto(self, shares, price, side, result, feasible, price_hint):
        """Report a structurally blocked setup once, with the inputs that would clear it."""
        notional = price * shares
        remedy = ('min-size={} sh'.format(feasible) if feasible else 'min-size=none')
        if price_hint:
            remedy += ' or price>=Y{:.{}f}'.format(price_hint, self.price_decimals)
        self._log('[NET-ADMISSION-VETO] {} q={} space={:.2f} costs={:.2f} required={:.2f} '
                  '(needs {:.3f}% vs {:.3f}% modelled round trip); {}; silent until price, '
                  'size, signal or date changes; not a profitability forecast'.format(
                      side, shares, result.get('gross_space', 0), result.get('stress_cost', 0),
                      result.get('required_space', 0),
                      result.get('required_space', 0) / notional * 100 if notional else 0,
                      result.get('stress_cost', 0) / notional * 100 if notional else 0,
                      remedy))

    def _net_admission(self, shares, price, side):
        """Admit, or veto once instead of re-deriving the same verdict each tick.

        Size zero is not an admission question: nothing is orderable, so it is
        reported as a sizing refusal instead of a cost veto with meaningless
        zeroed space and cost figures.
        """
        if not shares or shares < self.trade_lot:
            self._log('[NET-ADMISSION-SKIP] {} q={} below one lot={}; no order to admit'.format(
                side, shares, self.trade_lot))
            return False
        if self._admission_veto(shares, price, side):
            return False
        result = self._admission(shares, price, side)
        if result['allowed']:
            self.st['admission_veto'] = None
            return True
        feasible, price_hint = self._admission_hint(shares, price, side)
        self.st['admission_veto'] = dict(
            key=self._admission_veto_key(shares, side), side=side, shares=int(shares),
            price=float(price), clear_price=price_hint, clear_size=feasible,
            entered=cfg.now_hms())
        self._log_admission_veto(shares, price, side, result, feasible, price_hint)
        return False

    def _log_net_attribution(self, price):
        metrics = self.net_attribution.mark(price)
        self._log('[T-NET-EST] realized-gross={:.2f} inventory={:.2f} fees-est={:.2f} '
                  'incremental-vs-hold-est={:.2f} delta-shares={}; own T fills this process only, '
                  'dividends/outside trades excluded; not broker net PnL'.format(
                      metrics['realized_gross'], metrics['inventory_component'],
                      metrics['estimated_fees'], metrics['incremental_net_estimate'], metrics['delta_shares']))

    def _buyback_limit_price(self, fallback_price):
        tick = self.ctx.get_full_tick([self.stock_qmt]).get(self.stock_qmt, {})
        ask_prices = tick.get('askPrice', []) or []
        ask1 = float(ask_prices[0]) if len(ask_prices) > 0 and ask_prices[0] else 0.0
        base_price = ask1 if ask1 > 0 else float(fallback_price or 0.0)
        return self._price(base_price) if base_price > 0 else 0.0

    def _submit_buyback_order(self, shares, fallback_price, label):
        limit_price = self._buyback_limit_price(fallback_price)
        if limit_price <= 0:
            self._log('[{} SKIP] FIX buyback price unavailable'.format(label))
            return 'SKIP', 0
        self._last_buyback_price = limit_price
        execution_result = self._submit_order(shares, limit_price, label, style='FIX')
        status = execution_result[0]
        delta = execution_result[1]
        if delta:
            self._last_buyback_price = self._execution_price
        return status, delta

    # ═══ 下单 ═══

    def _submit_order(self, shares, price, label, style='COMPETE'):
        self._last_executed_order = None
        if str(style).upper() == 'FIX':
            price = self._price(price)
        side = 'SELL' if shares < 0 else 'BUY'
        is_new_leg = label in ('REV-T sell', 'FWD-T buy')
        if not is_new_leg and abs(shares) < self.trade_lot:
            if self.portfolio.manual_review.get(self.stock_qmt) != abs(shares):
                self.portfolio.manual_review[self.stock_qmt] = abs(shares)
                self._log('[CLOSE-RESIDUAL-MANUAL] {} shares={} below lot={}; '
                          'retain exact leg, no overbuy; new entries blocked'.format(
                              side, abs(shares), self.trade_lot))
            return 'SKIP', 0
        if is_new_leg and ((side == 'SELL' and cfg.now_hms() >= SHORT_NEW_ENTRY_CUTOFF)
                           or cfg.now_hms() >= '14:57:00'):
            self._log('[ORDER-SKIP] new-leg submission cutoff; closing orders remain eligible')
            return 'SKIP', 0
        if is_new_leg and self._new_leg_block_reason():
            return 'SKIP', 0
        try:
            tick = self.ctx.get_full_tick([self.stock_qmt]).get(self.stock_qmt, {})
            now = _time.time()
            if not self._tick_is_current(tick, datetime.fromtimestamp(now).strftime('%Y%m%d'), now):
                return 'SKIP', 0
            current_price = float(tick.get('lastPrice', 0) or 0)
            if not math.isfinite(current_price) or current_price <= 0:
                return 'SKIP', 0
            if str(style).upper() != 'FIX':
                # Use a bounded limit rather than an unbounded peer-price order.
                prices = tick.get('askPrice' if side == 'BUY' else 'bidPrice', []) or []
                price = float(prices[0]) if prices and prices[0] else current_price
                price = self._price(price)
                style = 'FIX'
            if not math.isfinite(price) or price <= 0:
                return 'SKIP', 0
        except (TypeError, ValueError, AttributeError) as error:
            self._log('[ORDER-SKIP] invalid final quote: {}'.format(error))
            return 'SKIP', 0
        planned = self._new_t_shares(price, side) if is_new_leg else abs(shares)
        if side == 'SELL':
            actual = self._clamp_sell_shares(planned)
        else:
            actual = self._clamp_buy_shares(planned, price)
        actual = actual // self.trade_lot * self.trade_lot
        if is_new_leg and self._new_leg_block_reason():
            return 'SKIP', 0
        if is_new_leg:
            if side == 'SELL':
                sizing = 'sellable-fraction={:.0f}% (first sale 60%, later remaining)'.format(
                    self._rev_t_sell_fraction() * 100)
            else:
                sizing = 'target=Y{:.0f} base-fraction={:.0f}%'.format(
                    T_TARGET_VALUE, T_POSITION_FRACTION * 100)
            self._log(self._fmt('[T-SIZE] {} | price=Y{:.2f} {} | {} units x {} sh '
                      '= {} sh (~Y{:.0f})',
                          label, price, sizing, actual // self.trade_lot,
                          self.trade_lot, actual, price * actual))
        if actual < self.trade_lot:
            self._log('[{} SKIP] {} 不足: planned {} actual {}'.format(
                label, '可卖' if side == 'SELL' else '现金', planned, actual))
            return 'SKIP', 0
        if is_new_leg and not self._net_admission(actual, price, side):
            return 'SKIP', 0
        if self.dry_run:
            self._log('[SIGNAL-ORDER] {} {} shares={} price={}'.format(
                label, side, actual, price))
            return 'SKIP', 0
        signed = -actual if side == 'SELL' else actual
        self._log(self._fmt('[ORDER-{}] Y{:.2f} × {} sh', label, price, actual))
        if self.portfolio.order_uncertain or self.portfolio.seed.pending:
            self._log('[ORDER-BLOCKED] account has unresolved order')
            return 'SKIP', 0
        final_tick = self.ctx.get_full_tick([self.stock_qmt]).get(self.stock_qmt, {})
        final_now = _time.time()
        if not self._tick_is_current(final_tick, datetime.fromtimestamp(final_now).strftime('%Y%m%d'), final_now):
            return 'SKIP', 0
        submit_hms = cfg.now_hms()
        if is_new_leg and ((side == 'SELL' and submit_hms >= SHORT_NEW_ENTRY_CUTOFF)
                           or submit_hms >= '14:57:00'):
            self._log('[ORDER-SKIP] new-leg submission cutoff after final checks')
            return 'SKIP', 0
        order_id = order_shares(
            self.stock_qmt, signed, style, price, self.ctx, ACCOUNT)
        if order_id is None or str(order_id) in ('', '0', '-1'):
            self._log('[ORDER-REJECTED] no valid order id')
            self.portfolio.order_uncertain = True
            raise RuntimeError('submission outcome unknown')
        if str(order_id) in self.portfolio.own_order_ids:
            self._log('[ORDER-ID-REUSED] order={}'.format(order_id))
            self.portfolio.order_uncertain = True
            raise RuntimeError('duplicate broker order id')
        self.portfolio.own_order_ids.add(str(order_id))
        self._submitted_order_id = order_id
        execution_result = self._wait_for_fill(signed, label, price)
        status = execution_result[0]
        delta = execution_result[1]
        if delta:
            self._last_executed_order = dict(order_id=order_id, shares=abs(delta))
        return status, delta

    def _wait_for_fill(self, expected_shares_delta, label, trade_price,
                       timeout_sec=FILL_TIMEOUT_SEC):
        wanted = abs(expected_shares_delta)
        sign = 1 if expected_shares_delta > 0 else -1
        order_id = self._submitted_order_id
        cache_key = str(order_id)
        request_key = (expected_shares_delta, label)
        if cache_key in self._fill_results:
            previous_request, result, fill_price = self._fill_results[cache_key]
            if previous_request != request_key:
                self.portfolio.order_uncertain = True
                raise RuntimeError('inconsistent cached order request')
            self._execution_price = fill_price
            return result
        deadline = _time.monotonic() + timeout_sec
        cancelled = False
        while True:
            try:
                order = self.conn.trader.query_stock_order(
                    self.conn._account_obj, order_id)
                if order is not None:
                    ids = (str(getattr(order, 'order_id', '')),
                           str(getattr(order, 'order_sysid', '')))
                    if order.stock_code != self.stock_qmt or str(order_id) not in ids:
                        raise RuntimeError('inconsistent order identity')
                    volume = int(order.traded_volume or 0)
                    actual_price = float(order.traded_price or 0)
                    if volume < 0 or volume > wanted:
                        raise RuntimeError(
                            'inconsistent traded volume {} for wanted {}'.format(
                                volume, wanted))
                    status_code = int(order.order_status)
                    terminal = status_code in TERMINAL_ORDER_STATUSES
                    if ((status_code == 56 and volume != wanted) or
                            (status_code == 57 and volume > 0) or
                            (terminal and volume > 0 and
                             (not math.isfinite(actual_price) or actual_price <= 0))):
                        raise RuntimeError('inconsistent terminal fill report')
                    if terminal and volume == 0:
                        return 'TIMEOUT', 0
                    if ((volume == wanted or terminal) and volume > 0 and
                            math.isfinite(actual_price) and actual_price > 0):
                        # A ladder rung is a base-position sale, not a T leg
                        # close, so it has no leg to reconcile against. Record
                        # the cash effect through the position refresh only.
                        if label == 'LADDER-EXIT':
                            gross = completed = cycle = 0.0
                        else:
                            book = deepcopy(self.execution_book)
                            attribution = deepcopy(self.net_attribution)
                            try:
                                execution_metrics = book.record(
                                    order_id, label, sign * volume, actual_price)
                                attribution.record(order_id, sign * volume, actual_price, execution_metrics[0])
                            except Exception as error:
                                raise RuntimeError('accounting reconciliation required: ' + str(error)) from error
                            gross = execution_metrics[0]
                            completed = execution_metrics[1]
                            cycle = execution_metrics[2]
                            self.execution_book = book
                            self.net_attribution = attribution
                        self._execution_price = actual_price
                        if label in ('REV-T sell', 'FWD-T buy'):
                            self._cycle_opened_at = datetime.now()
                        self.total_pnl += gross
                        self.st['day_pnl'] = self.st.get('day_pnl', 0) + gross
                        self.total_t_days += int(completed)
                        self._last_cycle_gross = cycle
                        self.portfolio.own_order_ids.update(
                            v for v in ids if v)
                        result = (('FILLED' if volume == wanted else 'PARTIAL'), sign * volume)
                        self._fill_results[cache_key] = (request_key, result, actual_price)
                        # Auxiliary I/O cannot turn a known fill into an unknown order.
                        try:
                            if self._refresh_position() is False:
                                raise RuntimeError('position refresh failed')
                            self._position_refresh_failed = False
                            self.portfolio.position_reconcile_required.discard(self.stock_qmt)
                        except Exception as error:
                            self._position_refresh_failed = True
                            self.portfolio.position_reconcile_required.add(self.stock_qmt)
                            self._safe_execution_log('[POSITION-RECONCILE] confirmed fill retained; ' + str(error))
                        residual = sum(quantity for legs in self.execution_book.legs.values()
                                       for _, quantity in legs) % self.trade_lot
                        if residual:
                            self.portfolio.manual_review[self.stock_qmt] = residual
                            self._safe_execution_log('[CLOSE-RESIDUAL-MANUAL] odd partial fill {}; '
                                'preserve actual quantity; new entries blocked'.format(volume))
                        try:
                            self._log_net_attribution(actual_price)
                            if completed:
                                self._log(self._fmt('[CYCLE-CLOSED] {} gross=Y{:.2f}', label, cycle))
                            self._log(self._fmt('[EXECUTION] order={} {} qty={} avg=Y{:.4f} '
                                      'realized-gross=Y{:.2f} fees=NOT-INCLUDED',
                                          order_id, label, volume, actual_price, gross))
                        except Exception:
                            pass
                        return result
            except RuntimeError:
                self.portfolio.order_uncertain = True
                raise
            except (ValueError, TypeError, AttributeError) as error:
                self.portfolio.order_uncertain = True
                raise RuntimeError('inconsistent broker report: ' + str(error)) from error
            except Exception as error:
                self._log('[EXECUTION-WAIT] order={} {}'.format(order_id, error))
            if _time.monotonic() >= deadline:
                if not cancelled:
                    self.conn.cancel_order(order_id)
                    cancelled = True
                    deadline = _time.monotonic() + timeout_sec
                else:
                    self.portfolio.order_uncertain = True
                    raise RuntimeError('unresolved broker order ' + str(order_id))
            _time.sleep(0.5)

    def _safe_execution_log(self, message):
        try:
            self._log(message)
        except Exception:
            pass

    # ═══ 信号 ═══

    def _rev_sell_trigger(self, signal=None):
        source = (self.st.get('daily_signal') or {}) if signal is None else signal
        return short_confirmation_price(source.get('sell_trigger', 0.0), price_tick=self.price_tick)

    def _short_block_reason(self):
        signal = self.st.get('daily_signal') or {}
        return (self.st.get('short_reason') or
                signal.get('short_reason') or
                signal.get('blocked_reason') or
                'unknown')

    def _update_fwd_buy_trigger(self, price):
        st = self.st
        signal = st.get('daily_signal') or {}
        if (st.get('fstate') != STATE_IDLE or
                signal.get('trigger_base') == 'CLOSE_FILL_ATR' or
                not math.isfinite(price) or price <= 0):
            return
        current_trail = self._price(price * (1.0 - cfg.BUY_TRIGGER_TRAIL))
        max_trail = max(st.get('bt_max_trail', 0), current_trail)
        floor = signal.get('buy_trigger_floor', 0)
        st['bt_max_trail'] = max_trail
        signal['buy_trigger_trail'] = current_trail
        signal['buy_trigger_max_trail'] = max_trail
        signal['buy_trigger'] = max(floor, max_trail)
        signal['sellback_target_hint'] = self._price(
            signal['buy_trigger'] * (1.0 + cfg.SELLBACK_RISE_PCT))

    def _recalc_open_trigger(self, tick_data, price):
        sig = self.st.get('daily_signal') or {}
        if 'buy_trigger' not in sig:
            if not self.st.get('_incomplete_signal_logged', False):
                self.st['_incomplete_signal_logged'] = True
                self._log('[TRIGGER-SKIP] daily signal incomplete; '
                          'waiting for successful re-initialization')
            return False
        open_now = float(tick_data.get('open', 0) or 0)
        open_old = float(sig.get('open_price', 0) or 0)
        if open_now <= 0 or (open_old > 0 and abs(open_now - open_old) < 0.005):
            return False
        atr_pct = float(sig.get('atr_pct', 0) or 0)
        units = float(sig.get('sell_mult', 0.40)) * cfg.SELL_TRIGGER_SCALE
        raw = open_now * (1.0 + atr_pct * units)
        range_cap = open_now * (1.0 + float(sig.get('daily_range_ma10', 0.0) or 0.0)
                                * cfg.DAILY_RANGE_CAP_MULT)
        capped = bool(cfg.DAILY_RANGE_CAP_ENABLED and raw > range_cap)
        old_trig = self._rev_sell_trigger(sig)
        sig['sell_trigger'] = self._price(range_cap if capped else raw)
        sig['sell_trigger_raw'] = self._price(raw)
        sig['range_capped'] = capped
        sig['open_price'] = open_now
        sig['buy_trigger_floor'] = self._price(
            open_now * (1.0 - cfg.BUY_TRIGGER_PCT))
        self._update_fwd_buy_trigger(price)
        sig['sellback_target_hint'] = self._price(
            sig['buy_trigger'] * (1.0 + cfg.SELLBACK_RISE_PCT))
        self._log(self._fmt('[SELL-TRIG RECALC] open Y{:.2f}→Y{:.2f} confirmation Y{:.2f}→Y{:.2f}',
            open_old, open_now, old_trig, self._rev_sell_trigger(sig)))
        return True

    def _log_sell_trigger_hit(self, price):
        """Log confirmation once while idle; a hit only starts peak tracking."""
        st = self.st
        if st.get('fstate', STATE_IDLE) != STATE_IDLE:
            return False
        trigger = self._rev_sell_trigger()
        if (not math.isfinite(price) or price <= 0 or
                not math.isfinite(trigger) or trigger <= 0 or price < trigger):
            return False
        cycle = int(st.get('trade_count_short', 0) or 0) + 1
        enabled = bool(st.get('do_short', False))
        hit_key = '{}:{}:{}'.format(cycle, trigger, enabled)
        if st.get('_sell_trigger_hit_key') == hit_key:
            return False
        st['_sell_trigger_hit_key'] = hit_key
        planned = calculate_rev_t_sell_shares(
            st.get('base_can_use', 0), self.trade_lot, self._rev_t_sell_fraction())
        status = 'ENABLED planned={} sh'.format(planned) if enabled else (
            'BLOCKED {}'.format(self._short_block_reason()))
        self._log(self._fmt('[SELL-TRIG HIT] price Y{:.2f} >= confirmation Y{:.2f} | '
                  'REV-T setup={} {} | peak tracking only; no order yet',
                      price, trigger, cycle, status))
        return True

    def _log_daily_plan_formulas(self, signal, base_can_use):
        """Print the numeric formulas behind both inner-layer trade plans."""
        open_price = float(signal.get('open_price', 0.0) or 0.0)
        atr_pct = float(signal.get('atr_pct', 0.0) or 0.0)
        sell_mult = float(signal.get('sell_mult', 0.0) or 0.0)
        raw_default = open_price * (
            1.0 + atr_pct * sell_mult * cfg.SELL_TRIGGER_SCALE)
        sell_raw = float(signal.get('sell_trigger_raw', raw_default) or 0.0)
        range_pct = float(signal.get('daily_range_ma10', 0.0) or 0.0)
        range_cap = self._price(
            open_price * (1.0 + range_pct * cfg.DAILY_RANGE_CAP_MULT))
        base_trigger = float(signal.get('sell_trigger', 0.0) or 0.0)
        sell_trigger = self._rev_sell_trigger(signal)
        range_capped = bool(signal.get('range_capped', False))

        if cfg.DAILY_RANGE_CAP_ENABLED:
            selected_by = 'CAP' if range_capped else 'RAW'
            final_formula = (
                self._fmt('min(raw Y{:.2f}, cap Y{:.2f}) [{}]',
                    sell_raw, range_cap, selected_by))
        else:
            final_formula = self._fmt('raw Y{:.2f} [range-cap OFF]', sell_raw)
        self._log(
            self._fmt('[REV-T FORMULA] raw Y{:.2f} = open Y{:.2f} × '
            '(1 + ATR {:.2f}% × mult {:.3f} × scale {:.2f}); '
            'cap Y{:.2f} = open Y{:.2f} × '
            '(1 + rangeMA10 {:.2f}% × cap-mult {:.2f}); '
            'base Y{:.2f} = {}',
                sell_raw, open_price, atr_pct * 100, sell_mult,
                cfg.SELL_TRIGGER_SCALE, range_cap, open_price,
                range_pct * 100, cfg.DAILY_RANGE_CAP_MULT,
                base_trigger, final_formula))
        self._log(self._fmt('[REV-T FORMULA] confirmation Y{:.2f} = ceil_tick('
                  'base Y{:.2f} x (1 + {:.2f}%)); then peak pullback >= {:.2f}% '
                  'and >= {} subsequent strategy checks',
                      sell_trigger, base_trigger, SHORT_TRIGGER_BUFFER_PCT * 100,
                      SHORT_CONFIRM_MIN_PULLBACK_PCT * 100, SHORT_CONFIRM_MIN_BARS))

        buyback_trigger = self._price(
            sell_trigger * (1.0 - atr_pct * self._buyback_trigger_mult(signal)))
        self._log(
            self._fmt('[REV-T ESTIMATE] buyback Y{:.2f} if actual sell fill Y{:.2f} × '
            '(1 - ATR {:.2f}% × {:.2f})',
                buyback_trigger, sell_trigger, atr_pct * 100,
                self._buyback_trigger_mult(signal)))

        sellable = max(0, int(base_can_use or 0))
        sell_shares = calculate_rev_t_sell_shares(
            sellable, self.trade_lot, self._rev_t_sell_fraction())
        if sellable < self.trade_lot:
            self._log('[REV-T SIZE] 0 sh because sellable {} < 1 lot {}'.format(
                sellable, self.trade_lot))
        else:
            self._log(
                '[REV-T SIZE] min({}, max({}, floor('
                '{} × {:.0f}% / {}) × {})) = {} sh'.format(
                    sellable, self.trade_lot, sellable,
                    self._rev_t_sell_fraction() * 100, self.trade_lot,
                    self.trade_lot, sell_shares))

        buy_floor_default = self._price(
            open_price * (1.0 - cfg.BUY_TRIGGER_PCT))
        buy_floor = float(
            signal.get('buy_trigger_floor', buy_floor_default) or 0.0)
        buy_trail = float(signal.get(
            'buy_trigger_max_trail',
            signal.get('buy_trigger_trail', 0.0)) or 0.0)
        buy_trigger = float(signal.get('buy_trigger', 0.0) or 0.0)
        sellback = float(signal.get('sellback_target_hint', 0.0) or 0.0)
        self._log(
            self._fmt('[FWD-T FORMULA] buy Y{:.2f} = max('
            'floor Y{:.2f} = open Y{:.2f} × (1 - {:.2f}%), '
            'trail-max Y{:.2f} = max-observed(price × (1 - {:.2f}%)))',
                buy_trigger, buy_floor, open_price,
                cfg.BUY_TRIGGER_PCT * 100, buy_trail,
                cfg.BUY_TRIGGER_TRAIL * 100))
        self._log(
            self._fmt('[FWD-T FORMULA] sellback Y{:.2f} = buy Y{:.2f} × '
            '(1 + {:.2f}%)',
                sellback, buy_trigger, cfg.SELLBACK_RISE_PCT * 100))

    def _print_daily_brief(self, signal):
        """开盘前的完整交易计划：周期止损 + 多票回场 + 内层触发价。"""
        st = self.st
        risk_on = st.get('risk_on', True)
        exit_s = st.get('risk_exit_signal', False)
        entry_s = st.get('risk_entry_signal', False)
        position_peak = st.get('risk_position_peak', 0)
        market_peak = st.get('risk_market_peak', 0)
        atr = st.get('risk_atr', 0)
        stop = position_peak - RISK_K_ATR * atr
        ma20 = st.get('risk_ma20', 0)
        votes = st.get('risk_entry_votes') or {}
        vote_count = st.get('risk_entry_vote_count', 0)
        vote_streak = st.get('risk_entry_confirmation_streak', 0)
        base_shares = st.get('base_shares', 0)
        base_can_use = st.get('base_can_use', 0)
        avail_cash = st.get('avail_cash', 0)

        self._log('[RISK] {} | {}'.format(
            'OBSERVE-ON' if risk_on else 'OBSERVE-OFF',
            st.get('risk_reason', '')))
        self._log(self._fmt('[ANCHORS] epoch-peak Y{:.2f} stop Y{:.2f} ATR {:.2f} | '
                  'market-peak(observe-only) Y{:.2f}',
                      position_peak, stop, atr, market_peak))
        self._log('[VOTES] above-MA20={} MA20-rising={} short-breakout={} '
                  '=> {}/3; confirm {}/{}'.format(
                      votes.get('above_ma20', False),
                      votes.get('ma20_rising', False),
                      votes.get('short_breakout', False),
                      vote_count, vote_streak, RISK_ENTRY_CONFIRM_DAYS))

        action = ('EXIT observed' if exit_s else
                  'REENTRY observed' if entry_s else 'no transition')
        self._log('[RISK-OBSERVE] {}；不下单、不改变持仓、不阻断内层'.format(action))

        # ── 内层：REV-T / FWD-T 计划（与外层观察状态无关）──
        curr_price = signal.get('plan_price') or signal.get('open_price', 0)
        do_short = st.get('do_short', False)
        do_long = st.get('do_long', False)
        sell_trig = self._rev_sell_trigger(signal)
        buy_trig = signal.get('buy_trigger', 0)
        sellback = signal.get('sellback_target_hint', 0)
        long_lots = st.get('long_lots', 0)

        self._log_daily_plan_formulas(signal, base_can_use)

        if do_short:
            atr_pct = signal.get('atr_pct', 0)
            buyback_trig = self._price(
                sell_trig * (1.0 - atr_pct * self._buyback_trigger_mult(signal)))
            gap = sell_trig - curr_price if curr_price > 0 else 0
            sell_shares = calculate_rev_t_sell_shares(
                base_can_use, self.trade_lot, self._rev_t_sell_fraction())
            self._log(self._fmt('[REV-T] ENABLED sell {} sh ({:.0f}% target, one-lot '
                      'minimum) | '
                      'confirmation Y{:.2f} (距现价 +Y{:.2f}, +{:.1f}%) | '
                      'buyback hint Y{:.2f} (-{:.1f}%; actual sell fill locks plan)',
                          sell_shares, self._rev_t_sell_fraction() * 100,
                          sell_trig, gap,
                          gap / curr_price * 100 if curr_price > 0 else 0,
                          buyback_trig,
                          atr_pct * self._buyback_trigger_mult(signal) * 100))
        else:
            self._log('[REV-T] BLOCKED: {}'.format(self._short_block_reason()))
        if do_long:
            gap = curr_price - buy_trig if curr_price > 0 else 0
            self._log(self._fmt('[FWD-T] ENABLED {} lots | buy Y{:.2f} (距现价 -Y{:.2f}, -{:.1f}%) | '
                      'sellback Y{:.2f} (+{:.1f}%)',
                          long_lots, buy_trig, gap,
                          gap / curr_price * 100 if curr_price > 0 else 0,
                          sellback, cfg.SELLBACK_RISE_PCT * 100))
        else:
            self._log('[FWD-T] BLOCKED: {}'.format(
                st.get('long_reason', 'unknown')))

        # ── 账户 ──
        self._log('[ACCOUNT] {} sh (sellable {}) | cash Y{:,}'.format(
            base_shares, base_can_use, int(avail_cash)))

        # ── 关键价格标记 ──
        self._log(self._fmt('[PRICE-MAP] stop Y{:.2f} | MA20 Y{:.2f} | 现价 Y{:.2f}',
            stop, ma20, curr_price))

    # ═══ 状态机（与 v0562 相同）═══

    def _handle_idle(self, price):
        st = self.st
        if not INTRADAY_T_ENABLED:
            return
        signal = st.get('daily_signal', {})
        if self._new_leg_block_reason():
            return
        if st.get('do_short', False):
            if cfg.now_hms() >= SHORT_NEW_ENTRY_CUTOFF:
                return
            trigger = self._rev_sell_trigger()
            if trigger > 0 and price >= trigger:
                can_use = st.get('base_can_use', st['base_shares'])
                if can_use < self.trade_lot:
                    return
                tc = st.get('trade_count_short', 0)
                if tc >= cfg.MAX_DAILY_TRADES or st.get('locked', False):
                    return
                # Admission is checked before the state machine engages: a setup
                # that cannot clear its own costs is never armed, so it cannot
                # consume peak tracking or re-fire on every subsequent tick.
                planned = calculate_rev_t_sell_shares(
                    can_use, self.trade_lot, self._rev_t_sell_fraction())
                if not self._net_admission(planned, price, 'SELL'):
                    return
                st['trade_count_short'] = tc + 1
                st['fstate'] = STATE_SPIKING
                st['peak_price'] = price
                st['short_arm_bars'] = 0
                st['short_arm_trigger'] = trigger
                st['state_enter_time'] = cfg.now_hms()
                self._log(self._fmt('[REV-T ARMED #{}/{}] Y{:.2f} >= confirmation Y{:.2f}; '
                          'track peak, then pullback >= {:.2f}% and >= {} '
                          'subsequent strategy checks',
                              tc + 1, cfg.MAX_DAILY_TRADES, price, trigger,
                              SHORT_CONFIRM_MIN_PULLBACK_PCT * 100, SHORT_CONFIRM_MIN_BARS))
                return
        if st.get('do_long', False):
            buy_trigger = signal.get('buy_trigger', 0)
            if price <= buy_trigger:
                tc = st.get('trade_count_long', 0)
                if tc >= cfg.MAX_DAILY_TRADES:
                    return
                if not self._net_admission(self._new_t_shares(price, 'BUY'), price, 'BUY'):
                    return
                st['trade_count_long'] = tc + 1
                st['fstate'] = STATE_BT_DIPPING
                st['bt_dip_price'] = price
                st['bt_buy_trigger'] = buy_trigger
                st['state_enter_time'] = cfg.now_hms()
                self._log(self._fmt('[FWD-T dip #{}/{}] Y{:.2f} <= Y{:.2f}',
                    tc + 1, cfg.MAX_DAILY_TRADES, price, buy_trigger))

    def _handle_spiking(self, price):
        st = self.st
        st['short_arm_bars'] = st.get('short_arm_bars', 0) + 1
        if price > st['peak_price']:
            st['peak_price'] = price
        peak = st['peak_price']
        trigger = st.get('short_arm_trigger', self._rev_sell_trigger())
        if confirmed_short_reversal(trigger, peak, price, st['short_arm_bars']):
            block_reason = self._new_leg_block_reason()
            if block_reason:
                self._log('[REV-T ARM CANCELED] {}'.format(block_reason))
                st['trade_count_short'] = max(0, st.get('trade_count_short', 0) - 1)
                st['fstate'] = STATE_IDLE
                st['peak_price'] = 0.0
                return
            atr_pct = st['daily_signal']['atr_pct']
            buyback_mult = self._buyback_trigger_mult(st['daily_signal'])
            buyback_pct = atr_pct * buyback_mult
            st['buyback_target'] = self._price(price * (1.0 - buyback_pct))
            st['buyback_target_pct'] = buyback_pct * 100
            st['buyback_tightened'] = False
            st['sell_elapsed_bars'] = 0
            st['state_enter_time'] = cfg.now_hms()
            execution_result = self._submit_order(-self.trade_lot, price, 'REV-T sell')
            status = execution_result[0]
            delta = execution_result[1]
            if delta:
                price = self._execution_price
            if status in ('SKIP', 'TIMEOUT'):
                if status == 'TIMEOUT':
                    self._log('[REV-T sell TIMEOUT]')
                st['trade_count_short'] = max(0, st.get('trade_count_short', 0) - 1)
                st['fstate'] = STATE_IDLE
                return
            actual_sold = -delta
            if actual_sold > 0:
                st['buyback_trigger_mult'] = buyback_mult
                self._log('[BUYBACK-REGIME] trend={} mult={:.2f}; locked for this REV-T cycle'.format(
                    st['daily_signal'].get('trend', 'unknown'), buyback_mult))
                st['rev_t_sell_fills'] = st.get('rev_t_sell_fills', 0) + 1
            st['buyback_target'] = self._price(price * (1.0 - buyback_pct))
            st['sell_fill_price'] = price
            st['short_legs'].append((price, actual_sold))
            if status == 'PARTIAL':
                self._log('[REV-T sell PARTIAL] {}'.format(actual_sold))
            st['fstate'] = STATE_SOLD
            self._log_rev_t_next_plan(actual_sold, price, buyback_pct)

    def _log_rev_t_next_plan(self, shares, sell_price, buyback_pct):
        """Log the complete buyback plan immediately after a REV-T sell fill."""
        if self.st.get('buyback_tightened', False):
            self._log(self._fmt('[NEXT-PLAN] REV-T buyback {} sh | sold Y{:.2f} | '
                      'active tightened touch <= Y{:.2f}; retained for this cycle | '
                      'then rebound >= {:.2f}% from low',
                          shares, sell_price, self.st['buyback_target'],
                          cfg.BOUNCE_PCT * 100))
            return
        normal_target = self._price(sell_price * (1.0 - buyback_pct))
        tightened_pct = buyback_pct * cfg.BUYBACK_TIGHTEN_MULT
        tightened_target = self._price(sell_price * (1.0 - tightened_pct))
        tighten_condition = self._price(sell_price * 0.995)
        self._log(self._fmt('[NEXT-PLAN] REV-T buyback {} sh | sold Y{:.2f} | '
                  'touch <= Y{:.2f} (-{:.2f}%) then rebound >= {:.2f}% from low',
                      shares, sell_price, normal_target, buyback_pct * 100,
                      cfg.BOUNCE_PCT * 100))
        self._log(self._fmt('[NEXT-PLAN] when elapsed continuous-session seconds > 30, if price > Y{:.2f}, '
                  'activate and retain touch <= Y{:.2f} (-{:.2f}%) for this cycle | '
                  'no end-of-day forced close; unclosed legs remain open',
                      tighten_condition, tightened_target,
                      tightened_pct * 100))

    def _sell_leg_stop_price(self):
        """Adverse price at which an open REV-T sell leg is closed at a bounded loss.

        Anchored to the actual sell fill and the ATR locked when the leg opened,
        not to a later daily ATR, so the bound cannot drift with the signal.
        """
        if SELL_LEG_ADVERSE_ATR_MULT <= 0:
            return 0.0
        st = self.st
        sp = float(st.get('sell_fill_price', 0) or 0)
        atr_pct = float((st.get('daily_signal') or {}).get('atr_pct', 0) or 0)
        if sp <= 0 or atr_pct <= 0:
            return 0.0
        return self._price(sp * (1.0 + atr_pct * SELL_LEG_ADVERSE_ATR_MULT), 'ceil')

    def _buy_leg_stop_price(self):
        """Adverse price at which an open FWD-T buy leg is closed at a bounded loss."""
        if SELL_LEG_ADVERSE_ATR_MULT <= 0:
            return 0.0
        st = self.st
        legs = st.get('long_legs') or []
        avg_bp = self._leg_avg_price(legs) if legs else float(st.get('bt_buy_fill_price', 0) or 0)
        atr_pct = float((st.get('daily_signal') or {}).get('atr_pct', 0) or 0)
        if avg_bp <= 0 or atr_pct <= 0:
            return 0.0
        return self._price(avg_bp * (1.0 - atr_pct * SELL_LEG_ADVERSE_ATR_MULT), 'floor')

    def _handle_sold(self, price):
        st = self.st
        sp = st['sell_fill_price']
        bt = st['buyback_target']
        # Adverse bound first: an open sell leg must not stay unbounded upward.
        stop = self._sell_leg_stop_price()
        if stop > 0 and price >= stop:
            legs = st['short_legs'] or [(sp, self.trade_lot)]
            shares = self._leg_shares(legs)
            # A REV-T sell cannot always be undone above its fill: the proceeds
            # cover a rise of roughly (proceeds/notional - 1) and no more. The
            # shortfall is a cash constraint, so the exit is clamped to the
            # quantity the account can actually buy, and the rest stays open
            # and keeps blocking new legs. Refusing to say this out loud is what
            # left legs stranded in v0639.
            affordable = self._clamp_buy_shares(shares, price)
            affordable = affordable // self.trade_lot * self.trade_lot
            if affordable < self.trade_lot:
                if not st.get('risk_exit_cash_warned'):
                    st['risk_exit_cash_warned'] = True
                    shortfall = price * shares * 1.001 - max(0.0, self._available_cash())
                    self._log(self._fmt('[REV-T RISK-EXIT BLOCKED] Y{:.2f} >= bound Y{:.2f} '
                              'but cash cannot buy back {} sh (shortfall ~Y{:.0f}); leg stays '
                              'open and blocks new legs until price returns or cash arrives',
                              price, stop, shares, shortfall))
                return
            self._log(self._fmt('[REV-T RISK-EXIT] Y{:.2f} >= adverse bound Y{:.2f} '
                      '(sell Y{:.2f} + {:.2f}% = ATR×{:.2f}); closing {} of {} sh '
                      'at a bounded loss', price, stop, sp,
                      (stop / sp - 1.0) * 100 if sp > 0 else 0,
                      SELL_LEG_ADVERSE_ATR_MULT, affordable, shares))
            bought = self._do_buyback(price, 'RISK-EXIT', limit_shares=affordable)
            if bought >= shares and shares > 0:
                st['risk_exit_cash_warned'] = False
                self._log(self._fmt('[REV-T RISK-EXIT done] buyback Y{:.2f} x {}sh; '
                          'cycle closed at bounded loss',
                          getattr(self, '_last_buyback_price', price), bought))
            elif bought > 0:
                self._log(self._fmt('[REV-T RISK-EXIT PARTIAL] bought {} of {} sh; '
                          '{} sh remain open', bought, shares, shares - bought))
            return
        if (not st.get('buyback_tightened', False)
                and self._elapsed_cycle_seconds() > BUYBACK_TIGHTEN_TRADING_SECONDS and price > sp * 0.995):
            # Lock to this sell's original distance, not a later daily ATR.
            buyback_pct = float(st.get('buyback_target_pct', 0) or 0) / 100
            if buyback_pct <= 0:
                buyback_pct = max(0.0, 1.0 - bt / sp)
            tightened_bt = self._price(max(sp * (1.0 - buyback_pct * cfg.BUYBACK_TIGHTEN_MULT), bt))
            st['buyback_target'] = tightened_bt
            st['buyback_tightened'] = True
            self._log(self._fmt('[BUYBACK-TIGHTENED] trading-seconds={:.1f} price=Y{:.2f} | '
                      'touch Y{:.2f} -> Y{:.2f}; retained until this cycle completes; '
                      'touch plus rebound still required',
                          self._elapsed_cycle_seconds(), price, bt, tightened_bt))
        active_bt = st['buyback_target']
        if price <= active_bt:
            st['fstate'] = STATE_DIPPING
            st['dip_price'] = price
            st['state_enter_time'] = cfg.now_hms()
            self._log(self._fmt('[Buyback trig {}] Y{:.2f}(-{:.2f}%)',
                '(tightened)' if st.get('buyback_tightened', False) else '', price,
                (sp - price) / sp * 100))

    def _handle_dipping(self, price):
        st = self.st
        if price < st['dip_price']:
            st['dip_price'] = price
        dip = st['dip_price'] or price
        bounce = (price - dip) / dip if dip > 0 else 0
        if bounce >= cfg.BOUNCE_PCT:
            legs = st['short_legs'] or [(st['sell_fill_price'], self.trade_lot)]
            total_shares = self._leg_shares(legs)
            self._log(self._fmt('[REV-T buyback trig] low Y{:.2f} bounce {:.2f}% → Y{:.2f}',
                dip, bounce * 100, price))
            bought = self._do_buyback(price, 'NORMAL')
            if bought >= total_shares and total_shares > 0:
                self._log(self._fmt('[REV-T done] buyback Y{:.2f} x {}sh',
                    getattr(self, '_last_buyback_price', price), bought))

    def _do_buyback(self, price, reason='', limit_shares=None):
        st = self.st
        legs = st['short_legs'] or [(st.get('sell_fill_price', price), self.trade_lot)]
        shares = self._leg_shares(legs)
        if limit_shares is not None:
            shares = min(shares, int(limit_shares))
        if shares <= 0:
            return 0
        execution_result = self._submit_buyback_order(shares, price, 'REV-T buyback({})'.format(reason))
        status = execution_result[0]
        delta = execution_result[1]
        if delta:
            price = self._execution_price
        bought = delta if delta > 0 else 0
        if bought <= 0:
            self._log('[Buyback {}-FAIL]'.format(reason))
            st['fstate'] = STATE_SOLD
            return 0
        if bought >= shares:
            st['short_legs'] = []
            st['leg_carried_in'] = False
            st['fstate'] = STATE_DONE
            self._recalculate_next_t_triggers('REV-T')
            self._try_resume()
            return bought
        st['short_legs'] = list(self.execution_book.legs.get('SHORT', []))
        st['fstate'] = STATE_SOLD
        self._log_rev_t_next_plan(
            self._leg_shares(st['short_legs']), st['sell_fill_price'],
            st['daily_signal']['atr_pct'] * self._buyback_trigger_mult())
        return bought

    def _handle_bt_dipping(self, price):
        st = self.st
        if price < st.get('bt_dip_price', price):
            st['bt_dip_price'] = price
        dip = st.get('bt_dip_price', price) or price
        bounce = (price - dip) / dip if dip > 0 else 0
        if bounce >= cfg.BOUNCE_PCT:
            block_reason = self._new_leg_block_reason()
            if block_reason:
                self._log('[FWD-T ARM CANCELED] {}'.format(block_reason))
                st['trade_count_long'] = max(0, st.get('trade_count_long', 0) - 1)
                st['fstate'] = STATE_BT_BOUGHT if st.get('long_legs') else STATE_IDLE
                st['bt_dip_price'] = 0.0
                return
            capacity = self._paired_long_capacity(price)
            if not capacity['can_long']:
                self._log('[FWD-T BLOCKED] {}'.format(capacity['long_reason']))
                st['trade_count_long'] = max(0, st.get('trade_count_long', 0) - 1)
                st['fstate'] = STATE_BT_BOUGHT if st.get('long_legs') else STATE_IDLE
                return
            execution_result = self._submit_order(self.trade_lot, price, 'FWD-T buy')
            status = execution_result[0]
            delta = execution_result[1]
            if delta:
                price = self._execution_price
            if status in ('SKIP', 'TIMEOUT'):
                st['trade_count_long'] = max(0, st.get('trade_count_long', 0) - 1)
                st['fstate'] = STATE_BT_BOUGHT if st.get('long_legs') else STATE_IDLE
                return
            st['fstate'] = STATE_BT_BOUGHT
            st['bt_buy_fill_price'] = price
            st['long_legs'].append((price, delta))
            avg_bp = self._leg_avg_price(st['long_legs'])
            st['bt_sellback_target'] = self._price(avg_bp * (1.0 + cfg.SELLBACK_RISE_PCT))
            if delta > 0:
                self._log_fwd_t_next_plan()

    def _log_fwd_t_next_plan(self):
        """Print the sellback plan after a confirmed FWD-T buy fill."""
        legs = self.st.get('long_legs', [])
        shares = self._leg_shares(legs)
        avg_price = self._leg_avg_price(legs)
        target = self.st.get('bt_sellback_target', 0.0)
        self._log(self._fmt('[NEXT-PLAN] FWD-T sellback {} sh | avg buy Y{:.4f} | '
                  'watch >= Y{:.2f} (+{:.2f}%) then pullback >= {:.2f}% from peak; '
                  'touching watch line alone does not sell',
                      shares, avg_price, target,
                      cfg.SELLBACK_RISE_PCT * 100, cfg.PULLBACK_PCT * 100))
        self._log('[NEXT-PLAN] no end-of-day forced close; unclosed legs '
                  'remain open; normal sellback uses available base holdings')

    def _handle_bt_bought(self, price):
        st = self.st
        # Mirror of the sell-leg bound: an open long leg must also be bounded downward.
        stop = self._buy_leg_stop_price()
        if stop > 0 and price <= stop:
            legs = st['long_legs'] or [(st.get('bt_buy_fill_price', price), self.trade_lot)]
            shares = self._leg_shares(legs)
            avg_bp = self._leg_avg_price(legs) or st.get('bt_buy_fill_price', 0)
            self._log(self._fmt('[FWD-T RISK-EXIT] Y{:.2f} <= adverse bound Y{:.2f} '
                      '(avg buy Y{:.2f} - {:.2f}% = ATR×{:.2f}); closing {} sh at a bounded '
                      'loss instead of carrying an open leg', price, stop, avg_bp,
                      (1.0 - stop / avg_bp) * 100 if avg_bp > 0 else 0,
                      SELL_LEG_ADVERSE_ATR_MULT, shares))
            total_shares = shares
            execution_result = self._submit_order(-total_shares, price, 'FWD-T sell')
            status, delta = execution_result[0], execution_result[1]
            if delta:
                price = self._execution_price
            if status in ('SKIP', 'TIMEOUT'):
                self._log('[FWD-T RISK-EXIT FAIL]')
                return
            sold = -delta
            if sold >= total_shares:
                st['long_legs'] = []
                st['leg_carried_in'] = False
                st['fstate'] = STATE_DONE
                self._recalculate_next_t_triggers('FWD-T')
                self._try_resume()
            else:
                st['long_legs'] = list(self.execution_book.legs.get('LONG', []))
                st['fstate'] = STATE_BT_BOUGHT
            return
        target = st.get('bt_sellback_target', 999999)
        if price >= target:
            st['fstate'] = STATE_BT_SPIKING
            st['bt_sell_peak_price'] = price
            avg_bp = self._leg_avg_price(st['long_legs']) or st.get('bt_buy_fill_price', 0)
            self._log(self._fmt('[FWD-T sellback watch] +{:.2f}% → Y{:.2f}',
                (price - avg_bp) / avg_bp * 100 if avg_bp > 0 else 0, price))

    def _handle_bt_spiking(self, price):
        st = self.st
        if price > st.get('bt_sell_peak_price', price):
            st['bt_sell_peak_price'] = price
        peak = st.get('bt_sell_peak_price', price)
        pullback = (peak - price) / peak if peak > 0 else 0
        if pullback >= cfg.PULLBACK_PCT:
            legs = st['long_legs'] or [(st.get('bt_buy_fill_price', price), self.trade_lot)]
            total_shares = self._leg_shares(legs)
            gross = sum((price - p) * s for p, s in legs)
            self._log(self._fmt('[FWD-T sell trig] peak Y{:.2f} pullback {:.2f}% → Y{:.2f}',
                peak, pullback * 100, price))
            execution_result = self._submit_order(-total_shares, price, 'FWD-T sell')
            status = execution_result[0]
            delta = execution_result[1]
            if delta:
                price = self._execution_price
            if status in ('SKIP', 'TIMEOUT'):
                self._log('[FWD-T sell FAIL]')
                st['fstate'] = STATE_BT_BOUGHT
                return
            sold = -delta
            if sold >= total_shares:
                st['long_legs'] = []
                st['leg_carried_in'] = False
                st['fstate'] = STATE_DONE
                self._recalculate_next_t_triggers('FWD-T')
                self._try_resume()
            else:
                st['long_legs'] = list(self.execution_book.legs.get('LONG', []))
                st['fstate'] = STATE_BT_BOUGHT
                if sold > 0:
                    self._log_fwd_t_next_plan()

    # ═══ 周期收尾 ═══

    def _recalculate_next_t_triggers(self, completed_by):
        st = self.st
        closing_order = getattr(self, '_last_executed_order', None)
        st['reentry_pending'] = dict(closing_order or {}, completed_by=completed_by)
        return self._retry_atr_reentry()

    def _retry_atr_reentry(self):
        pending = self.st.get('reentry_pending')
        if not pending:
            return False
        now = _time.monotonic()
        if now < pending.get('retry_at', 0):
            return False
        pending['retry_at'] = now + 5.0
        try:
            order_id = pending.get('order_id')
            if order_id is None:
                raise ValueError('closing order id unavailable')
            order = self.conn.trader.query_stock_order(self.conn._account_obj, order_id)
            if order is None or getattr(order, 'stock_code', '') != self.stock_qmt:
                raise ValueError('closing order not returned for this symbol')
            ids = (str(getattr(order, 'order_id', '')),
                   str(getattr(order, 'order_sysid', '')))
            if str(order_id) not in ids:
                raise ValueError('closing order id mismatch')
            price = float(getattr(order, 'traded_price', 0) or 0)
            quantity = int(getattr(order, 'traded_volume', 0) or 0)
            if not math.isfinite(price) or price <= 0 or quantity < pending.get('shares', 1):
                raise ValueError('closing execution price/volume not yet confirmed')
            history = self.st.get('reentry_history')
            if history is None:
                raise ValueError('completed daily history unavailable')
            result = calculate_atr_reentry(price, *[
                history[field].tolist() for field in ('open', 'high', 'low', 'close')],
                price_tick=self.price_tick)
            if result is None:
                raise ValueError('ATR history invalid or insufficient')
        except Exception as error:
            self._log('[NEXT-T WAIT] {}; new entries paused'.format(error))
            return False

        signal = self.st.get('daily_signal') or {}
        signal['sell_trigger'] = result['sell_trigger']
        signal['sell_trigger_raw'] = result['sell_trigger']
        signal['buy_trigger'] = result['buy_trigger']
        signal['buy_trigger_floor'] = result['buy_trigger']
        signal['buy_trigger_trail'] = result['buy_trigger']
        signal['buy_trigger_max_trail'] = result['buy_trigger']
        signal['sellback_target_hint'] = self._price(
            result['buy_trigger'] * (1 + cfg.SELLBACK_RISE_PCT))
        signal['trigger_base'] = 'CLOSE_FILL_ATR'
        signal['trigger_base_price'] = price
        signal['reentry'] = result
        scale_reentry_signal(signal, self.price_tick)
        self.st['daily_signal'] = signal
        self.st['bt_max_trail'] = result['buy_trigger']
        self.st['next_t_cycle'] = self.st.get('next_t_cycle', 0) + 1
        self.st['reentry_pending'] = None
        self._log('[NEXT-T #{}] {} | ATR={:.2f}% Q={:.2f}'.format(
            self.st['next_t_cycle'], pending['completed_by'],
            result['atr_pct'] * 100, result['quantile']))
        return True

    def _log_next_t_entry_plan(self, price, cash, sellable):
        """Publish concrete entry plans once after each closing execution."""
        st = self.st
        signal = st.get('daily_signal') or {}
        pending = st.get('reentry_pending')
        closing = getattr(self, '_last_executed_order', None) or {}
        now = cfg.now_hms()
        block = self._new_leg_block_reason()
        sell_trigger = self._rev_sell_trigger(signal)
        buy_trigger = float(signal.get('buy_trigger', 0) or 0)
        short_reason = block
        long_reason = block
        if not short_reason:
            if not st.get('do_short', False):
                short_reason = self._short_block_reason()
            elif now >= SHORT_NEW_ENTRY_CUTOFF:
                short_reason = 'new REV-T entry cutoff {}'.format(SHORT_NEW_ENTRY_CUTOFF)
            elif st.get('trade_count_short', 0) >= cfg.MAX_DAILY_TRADES:
                short_reason = 'daily REV-T limit reached'
            elif sellable < self.trade_lot or sell_trigger <= 0:
                short_reason = 'sellable shares or sell trigger unavailable'
        if not long_reason:
            if now >= '14:57:00' or (st.get('do_short') and now >= SHORT_NEW_ENTRY_CUTOFF):
                long_reason = 'current entry scheduler cutoff reached'
            elif not st.get('do_long', False):
                long_reason = st.get('long_reason') or 'FWD-T disabled'
            elif st.get('trade_count_long', 0) >= cfg.MAX_DAILY_TRADES:
                long_reason = 'daily FWD-T limit reached'
            elif sellable < self.trade_lot or buy_trigger <= 0:
                long_reason = 'T+1 pairing shares or buy trigger unavailable'
        sell_shares = calculate_rev_t_sell_shares(
            sellable, self.trade_lot, self._rev_t_sell_fraction())
        buy_shares = calculate_t_shares(
            buy_trigger, sellable, self.trade_lot,
            T_TARGET_VALUE, T_POSITION_FRACTION, cash) if buy_trigger > 0 else 0
        if not long_reason and (buy_shares < self.trade_lot or
                                cash < price * self.trade_lot * 1.01):
            long_reason = 'cash insufficient for one lot'
        key = (closing.get('order_id'), st.get('next_t_cycle', 0), bool(pending),
               sell_trigger, buy_trigger, sell_shares, buy_shares,
               short_reason, long_reason)
        if st.get('_next_entry_plan_key') == key:
            return
        st['_next_entry_plan_key'] = key
        if pending:
            self._log('[NEXT-PLAN] next-T WAIT: {}; new entries paused until '
                      'closing fill and ATR thresholds are verified'.format(block))
            return
        self._log(self._fmt('[NEXT-PLAN] next-T #{} | last fill Y{:.4f} | current Y{:.2f} | '
                  'sellable={} cash=Y{:.2f}; quantities rechecked at order time',
                      st.get('next_t_cycle', 0), self._execution_price or 0.0,
                      price, sellable, cash))
        self._log(self._fmt('[NEXT-PLAN] REV-T {} | confirmation >= Y{:.2f}, planned={} sh | '
                  'then peak pullback >= {:.2f}%, at least {} subsequent '
                  'strategy checks after confirmation',
                      'BLOCKED: ' + short_reason if short_reason else 'ENABLED',
                      sell_trigger, sell_shares,
                      SHORT_CONFIRM_MIN_PULLBACK_PCT * 100, SHORT_CONFIRM_MIN_BARS))
        self._log(self._fmt('[NEXT-PLAN] FWD-T {} | buy touch <= Y{:.2f}, planned={} sh | '
                  'rebound >= {:.2f}% from low; sellback watch = actual '
                  'avg buy x (1 + {:.2f}%), then peak pullback >= {:.2f}%',
                      'BLOCKED: ' + long_reason if long_reason else 'ENABLED',
                      buy_trigger, buy_shares, cfg.BOUNCE_PCT * 100,
                      cfg.SELLBACK_RISE_PCT * 100, cfg.PULLBACK_PCT * 100))

    def _try_resume(self, now_ts=None):
        """T 周期结束后尝试恢复：先重算 trigger，再检查容量，最后 resume。"""
        if now_ts is None:
            now_ts = _time.time()
        st = self.st
        # 1. 重算 ATR reentry trigger
        self._retry_atr_reentry()
        # 2. 检查容量
        self._refresh_position()
        price = self._cur_price()
        cash = max(0.0, self._available_cash())
        sellable = max(0, int(st.get('base_can_use', 0) or 0))
        tc_s = st.get('trade_count_short', 0)
        tc_l = st.get('trade_count_long', 0)
        self._log_next_t_entry_plan(price, cash, sellable)
        can_s = (sellable >= self.trade_lot and
                 tc_s < cfg.MAX_DAILY_TRADES and
                 not self._new_leg_block_reason())
        can_l = (cash >= price * self.trade_lot * 1.01 and
                 tc_l < cfg.MAX_DAILY_TRADES and
                 not self._new_leg_block_reason())
        if not (can_s or can_l):
            # 详细记录为什么不能恢复
            reasons = []
            if sellable < self.trade_lot:
                reasons.append('T+1 sellable={} < {}'.format(sellable, self.trade_lot))
            if cash < price * self.trade_lot * 1.01:
                reasons.append('cash Y{:.0f} < lot Y{:.0f}'.format(
                    cash, price * self.trade_lot * 1.01))
            if tc_s >= cfg.MAX_DAILY_TRADES:
                reasons.append('REV-T {}/{} max'.format(tc_s, cfg.MAX_DAILY_TRADES))
            if tc_l >= cfg.MAX_DAILY_TRADES:
                reasons.append('FWD-T {}/{} max'.format(tc_l, cfg.MAX_DAILY_TRADES))
            block = self._new_leg_block_reason()
            if block:
                reasons.append(block)
            if reasons and now_ts - st.get('_resume_log_ts', 0) >= 300:
                st['_resume_log_ts'] = now_ts
                self._log('[RESUME BLOCKED] {} | sellable={} cash=Y{:.0f}'.format(
                    '; '.join(reasons), sellable, cash))
            return
        st['fstate'] = STATE_IDLE
        st['peak_price'] = 0.0
        st['dip_price'] = 0.0
        st['sell_fill_price'] = 0.0
        st['buyback_target'] = 0.0
        st['buyback_tightened'] = False
        st['short_legs'] = []
        st['long_legs'] = []
        st['state_enter_time'] = cfg.now_hms()
        self._log('[RESUME] -> IDLE (sellable={} cash=Y{:.0f})'.format(sellable, cash))

    # ═══ 时段判定 ═══

    # 5 个时段，每个有自己的状态和日志策略：
    #   PRE_MARKET  (<09:30)    盘前准备：daily init + 计划预览
    #   MORNING     (09:30~11:30) 上午盘：风控执行 + 内层交易 + 心跳
    #   LUNCH       (11:30~13:00) 午休：状态快照
    #   AFTERNOON   (13:00~14:57) 下午盘：同上午，最后入场截止
    #   LATE        (14:57~15:00) 尾盘：仅按价格信号平已开交易腿
    #   POST_MARKET (>15:00)    盘后：收市摘要 + 明日预判

    _PERIOD_PRE_MARKET = 'PRE_MARKET'
    _PERIOD_MORNING = 'MORNING'
    _PERIOD_LUNCH = 'LUNCH'
    _PERIOD_AFTERNOON = 'AFTERNOON'
    _PERIOD_LATE = 'LATE'
    _PERIOD_POST_MARKET = 'POST_MARKET'

    def _detect_period(self, now_hms):
        """根据当前时间判定所属时段。"""
        if now_hms < '09:30:00':
            return self._PERIOD_PRE_MARKET
        if now_hms < '11:30:00':
            return self._PERIOD_MORNING
        if now_hms < '13:00:00':
            return self._PERIOD_LUNCH
        if now_hms < '14:57:00':
            return self._PERIOD_AFTERNOON
        if now_hms <= '15:00:00':
            return self._PERIOD_LATE
        return self._PERIOD_POST_MARKET

    def _try_daily_init(self, now_ts, today):
        """每日重置：记录翻仓、重新初始化、打印计划。返回是否成功。"""
        self._reset_previous_day(today)
        now_hms = cfg.now_hms()
        if now_hms < DAILY_PLAN_TIME:
            return False
        if (self.st.get('initialized', False) and
                self.st.get('trade_date', '') == today):
            return True
        if now_ts - self.st.get('last_init_time', 0.0) < 60.0:
            return False
        self.st['last_init_time'] = now_ts
        self.st['init_attempts'] = self.st.get('init_attempts', 0) + 1
        try:
            self._log('[DAILY-PREPARE] date={} scheduled={} actual={} '
                      'attempt={}; refresh state, prices and thresholds'.format(
                          today, DAILY_PLAN_TIME, now_hms, self.st['init_attempts']))
            tick_result = self._get_tick_price()
            tick_data = tick_result[0]
            price = tick_result[1]
            if price <= 0 or not self._tick_is_current(tick_data, today, now_ts):
                self._log('[INIT-WAIT] current-day price unavailable; retry in 60s')
                return False
            self._daily_init()
            signal = self.st.get('daily_signal') or {}
            ready = (self.st.get('initialized', False) and
                     self.st.get('trade_date', '') == today and
                     'sell_trigger' in signal and
                     'buy_trigger' in signal)
            if not ready:
                self._log('[INIT-WAIT] {} | retry in 60s; '
                          'no trigger calculation or order allowed'.format(
                              self.st.get('lock_reason') or
                              'daily signal incomplete'))
                return False
            self._print_daily_brief(signal)
            self._log(self._fmt('[DAILY-PLAN-READY] date={} scheduled={} price=Y{:.2f} '
                      'tick={} anchor={} Y{:.2f}; next: wait for trading '
                      'session and threshold confirmation',
                          today, DAILY_PLAN_TIME,
                          signal.get('plan_price', price),
                          signal.get('plan_tick_time', ''),
                          signal.get('open_price_source', ''),
                          signal.get('open_price', 0.0)))
            return True
        except Exception as e:
            self._lock_all_trading('daily init exception: {}'.format(e))
            self._log('[ERROR] init failed: {}'.format(e))
            _traceback.print_exc()
            return False

    def _get_tick_price(self):
        """获取当前 tick 价格。返回 (tick_data, price) 或 (None, 0)。"""
        tick = self.ctx.get_full_tick([self.stock_qmt])
        if self.stock_qmt not in tick:
            return None, 0
        tick_data = tick[self.stock_qmt]
        price = tick_data.get('lastPrice', 0)
        if not math.isfinite(price) or price <= 0:
            return tick_data, 0
        return tick_data, price

    def _tick_is_current(self, tick_data, today, now_ts):
        """Both supplied timestamps must be today's, <=10s old, <=2s future."""
        try:
            stamps = [tick_timestamp({key: tick_data[key]}) for key in ('time', 'timetag')
                      if (tick_data or {}).get(key)]
            valid = bool(stamps) and all(stamp is not None and math.isfinite(stamp)
                and -2 <= now_ts - stamp <= 10
                and datetime.fromtimestamp(stamp).strftime('%Y%m%d') == today for stamp in stamps)
        except (TypeError, ValueError, OverflowError, OSError):
            valid = False
        if valid:
            self._last_tick_guard_reason = ''
            return True
        reason = 'quote missing/stale/future; expected={} age range=[-2,10]s'.format(today)
        if (reason != self._last_tick_guard_reason or
                now_ts - self._last_tick_guard_log >= 30.0):
            self._last_tick_guard_reason = reason
            self._last_tick_guard_log = now_ts
            self._log('[STALE-TICK] {}; state machine and orders blocked'.format(
                reason))
        return False

    def _consume_tick(self, tick_data):
        stamp = tick_timestamp(tick_data)
        if self._last_processed_tick is not None and stamp <= self._last_processed_tick:
            return False
        self._last_processed_tick = stamp
        return True

    def _log_market_closed_once(self, today):
        if self._market_closed_logged_date == today:
            return
        self._market_closed_logged_date = today
        self._log('[MARKET-CLOSED] date={}; initialization, state transitions '
                  'and orders blocked'.format(today))

    # ═══ 各时段处理 ═══

    def _handle_pre_market(self, now_ts, today):
        """盘前：等待 daily init，每 300 秒心跳。"""
        self._try_daily_init(now_ts, today)
        if now_ts - self._last_heartbeat >= 300:
            self._last_heartbeat = now_ts
            self._file_log('[WAIT] 盘前 {} 等待开盘'.format(cfg.now_hms()))
        (yield 1)

    def _handle_morning(self, tick_data, price, now_ts):
        """上午盘：风控执行 + 内层交易 + 心跳。"""
        self._update_fwd_buy_trigger(price)
        self._retry_atr_reentry()
        # 09:30 后拿真实开盘价重算 trigger；集合竞价阶段绝不下单。
        self._recalc_open_trigger(tick_data, price)
        self._log_sell_trigger_hit(price)

        if not self._ensure_risk_transition(price, now_ts):
            (yield 1)
            return

        # 内层：状态机
        self._run_inner_state_machine(price, now_ts)

        if now_ts - self._last_heartbeat >= TRADE_PLAN_INTERVAL_SEC:
            self._last_heartbeat = now_ts
            self._heartbeat(price)
        (yield 0.5)

    def _handle_lunch(self, now_ts):
        """午休：状态快照，每 5 分钟打一次。"""
        if now_ts - self._last_heartbeat >= 300:
            self._last_heartbeat = now_ts
            fs = self.st.get('fstate', STATE_IDLE)
            risk = 'ON' if self.st.get('risk_on') else 'OFF'
            votes = self.st.get('risk_entry_vote_count', 0)
            self._file_log('[LUNCH] {} | risk={} votes={}/3 | {} trades today'.format(
                fs, risk, votes, self.total_t_days))
        (yield 10)

    def _handle_afternoon(self, tick_data, price, now_ts):
        """下午盘：同上午，最后入场截止 14:20。"""
        self._update_fwd_buy_trigger(price)
        self._retry_atr_reentry()
        self._log_sell_trigger_hit(price)

        if not self._ensure_risk_transition(price, now_ts):
            (yield 1)
            return

        self._run_inner_state_machine(price, now_ts)

        if now_ts - self._last_heartbeat >= TRADE_PLAN_INTERVAL_SEC:
            self._last_heartbeat = now_ts
            self._heartbeat(price)
        (yield 0.5)

    def _ensure_risk_transition(self, price, now_ts):
        """记录当日外层观察结果；它永远不阻断内层交易。"""
        st = self.st
        if st.get('risk_switch_done') == st.get('trade_date'):
            return True
        settled = self._apply_risk_switch(price)
        if settled:
            st['risk_switch_done'] = st.get('trade_date')
            self._refresh_capacity()
            return True
        if now_ts - self._last_heartbeat >= 30:
            self._last_heartbeat = now_ts
            self._file_log('[RISK-TRANSITION] status={}'.format(
                st.get('risk_transition_status', 'PENDING')))
        return False

    def _handle_late(self, tick_data, price, now_ts):
        """Close existing legs only on normal price signals; never force close."""
        fstate = self.st.get('fstate', STATE_IDLE)
        if fstate == STATE_SOLD:
            self._handle_sold(price)
        elif fstate == STATE_DIPPING:
            self._handle_dipping(price)
        elif fstate == STATE_BT_BOUGHT:
            self._handle_bt_bought(price)
        elif fstate == STATE_BT_SPIKING:
            self._handle_bt_spiking(price)
        if now_ts - self._last_heartbeat >= 30:
            self._last_heartbeat = now_ts
            fs = self.st.get('fstate', STATE_IDLE)
            self._file_log(self._fmt('[LATE] {} Y{:.2f} normal price signals only; '
                           'unclosed legs remain open at market close', fs, price))
        (yield 1)

    def _verified_close(self, tick_data, now_ts, today, now_hms):
        """Return the finalized same-day unadjusted daily close, never a tick."""
        if now_hms < POST_CLOSE_DATA_READY_TIME:
            return None, ''
        if now_ts - self._last_close_attempt < CLOSE_RETRY_SEC:
            return None, ''
        self._last_close_attempt = now_ts
        self.conn.refresh_daily_cache()
        snapshot = self.conn.load_daily_snapshot(
            5, today=today,
            tick_last_close=float((tick_data or {}).get('lastClose', 0) or 0),
            tick_time=((tick_data or {}).get('timetag') or
                       (tick_data or {}).get('time')),
            retries=1, retry_delay=0.0, now_hms=now_hms)
        if snapshot is None or snapshot.get('last_complete_date') != today:
            actual = snapshot.get('last_complete_date') if snapshot else 'unavailable'
            self._log('[CLOSE-WAIT] expected={} actual={}; retry in {}s'.format(
                today, actual, int(CLOSE_RETRY_SEC)))
            return None, ''
        close_price = float(snapshot['raw'].iloc[-1]['close'])
        if not math.isfinite(close_price) or close_price <= 0:
            self._log('[CLOSE-WAIT] invalid finalized close {}; retry in {}s'.format(
                close_price, int(CLOSE_RETRY_SEC)))
            return None, ''
        return close_price, 'RAW-DAILY'

    def _handle_post_market(self, tick_data, now_ts, today, now_hms):
        """盘后：正式日线可用后只打印一次收市摘要。"""
        if not self.st.get('_post_market_printed', False):
            verified_close = self._verified_close(
                tick_data, now_ts, today, now_hms)
            price = verified_close[0]
            source = verified_close[1]
            if price is not None:
                self.st['_post_market_printed'] = True
                self._print_post_market(price, today, source)
        (yield 30)

    def _submit_ladder_order(self, qty, price):
        """Sell base shares directly, outside the T execution book.

        The execution book reconciles every order against recorded T legs, so a
        base-position sale routed through `_submit_order` is rejected with
        'closing shares exceed recorded legs'. A ladder rung is not closing a T
        leg - it is a position decision - so it goes to the broker directly and
        only the position counters move.
        """
        if self.portfolio.order_uncertain or self.portfolio.seed.pending:
            self._log('[LADDER-BLOCKED] account has unresolved order')
            return 'SKIP', 0
        tick = self.ctx.get_full_tick([self.stock_qmt]).get(self.stock_qmt, {})
        now = _time.time()
        today = datetime.fromtimestamp(now).strftime('%Y%m%d')
        if not self._tick_is_current(tick, today, now):
            return 'SKIP', 0
        hms = cfg.now_hms()
        if not ('09:31:00' <= hms <= '14:56:00'):
            return 'SKIP', 0
        limit = self._price(price * 0.997, 'floor')
        if self.dry_run:
            self._log('[LADDER-SIGNAL] sell {} shares at limit {:.2f}'.format(qty, limit))
            return 'SIGNAL', 0
        order_id = order_shares(self.stock_qmt, -int(qty), 'FIX', limit, self.ctx, ACCOUNT)
        if order_id is None or str(order_id) in ('', '0', '-1'):
            self._log('[LADDER-REJECTED] no valid order id')
            self.portfolio.order_uncertain = True
            return 'SKIP', 0
        if str(order_id) in self.portfolio.own_order_ids:
            self._log('[LADDER-ID-REUSED] order={}'.format(order_id))
            self.portfolio.order_uncertain = True
            return 'SKIP', 0
        self.portfolio.own_order_ids.add(str(order_id))
        self._submitted_order_id = order_id
        result = self._wait_for_fill(-int(qty), 'LADDER-EXIT', limit)
        return result[0], result[1]

    def _ladder_amplitude(self, price_ref=0.0):
        """Median (high-low)/close over the recent daily bars, cached per day.

        Uses the strategy's own daily history rather than cfg.ATR_PERIOD ATR so
        the value matches the (high-low)/close statistic the rung table was
        fitted on.
        """
        cached = self.st.get('ladder_amplitude')
        if cached is not None:
            return float(cached)
        value = 0.0
        try:
            snapshot = self.conn.load_daily_snapshot(
                20, today=datetime.now().strftime('%Y%m%d'),
                tick_last_close=price_ref, retries=1, retry_delay=0.0)
            frame = (snapshot or {}).get('adjusted')
            if frame is not None and len(frame):
                ratios = sorted(
                    (float(row.high) - float(row.low)) / float(row.close)
                    for row in frame.itertuples()
                    if float(row.close) > 0)
                if ratios:
                    value = ratios[len(ratios) // 2]
        except Exception as error:
            self._log('[LADDER-AMPLITUDE] unavailable: {}; using fixed rungs'.format(error))
        self.st['ladder_amplitude'] = value
        if value > 0:
            self._log(self._fmt('[LADDER-AMPLITUDE] median daily range {:.2f}%; '
                      'rungs {}', value * 100, adaptive_rungs(value)))
        return value

    def _try_ladder_exit(self, price):
        """L1：底仓分批止盈。返回 True 表示这一笔已提交，跳过本 tick 的 T 逻辑。

        每一档只触发一次，卖出后不再上抬、不买回。命中即减少 base_can_use，
        T 引擎自然看到更少的可卖股数，两层不共享状态。
        """
        st = self.st
        if not LADDER_ENABLED:
            return False
        if st.get('locked', False):
            return False
        # 未平 T 腿占用的股数必须留着买回，只能卖"未被腿占用"的那部分。
        # 用真实持仓而非 base_can_use：后者已扣掉 ladder 自己卖过的股数，
        # 用它会让第二档永远拿不到可卖数量。
        open_shares = self._leg_shares(st.get('short_legs') or [])
        open_shares += self._leg_shares(st.get('long_legs') or [])
        total_can_use = int(st.get('base_shares', 0) or 0)
        shares = max(0, total_can_use - open_shares)
        # Anchor: broker cost basis when available; otherwise the first price
        # this process observed while it held shares. The fallback exists
        # because the replay broker reports open_price=0, and because a live
        # account's reported cost basis can be absent after a transfer-in.
        cost = float(st.get('base_cost', 0) or 0)
        if cost <= 0:
            anchor = float(st.get('ladder_anchor', 0) or 0)
            if anchor <= 0 and shares > 0 and price > 0:
                st['ladder_anchor'] = float(price)
                anchor = float(price)
                self._log(self._fmt('[LADDER-ANCHOR] no broker cost; anchored at '
                          'first observed Y{:.2f} x{} sh', anchor, shares))
            cost = anchor
        if shares < self.trade_lot or cost <= 0:
            return False
        fired = set(st.get('ladder_fired') or ())
        rungs = adaptive_rungs(self._ladder_amplitude(price))
        # Track the running high since the ladder began; the confirmation is
        # measured against it, so it must persist across days.
        peak = max(float(st.get('ladder_peak', 0) or 0), price)
        st['ladder_peak'] = peak
        hit, armed = confirmed_rung(price, cost, shares, fired, peak,
                                    set(st.get('ladder_armed') or ()),
                                    lot=self.trade_lot, rungs=rungs)
        st['ladder_armed'] = sorted(armed)
        if hit is None:
            return False
        index, level, lots = hit
        qty = min(lots * self.trade_lot, shares)
        if qty <= 0:
            return False
        self._log(self._fmt('[LADDER-EXIT] rung#{} level Y{:.2f} (cost Y{:.2f} x{}); '
                  'sell {} sh at Y{:.2f}',
                  index, level, cost, rungs[index][0], qty, price))
        status, delta = self._submit_ladder_order(qty, price)
        if -delta >= qty:
            fired.add(index)
            st['ladder_fired'] = sorted(fired)
            st['base_can_use'] = max(0, shares - qty)
            st['base_shares'] = max(0, int(st.get('base_shares', 0) or 0) - qty)
            # Laddered shares leave the T pool for good. Without this the T
            # engine treats the freed 100 sh as ordinary sellable base and buys
            # them straight back on the next dip, undoing the rung.
            st['ladder_sold_total'] = int(st.get('ladder_sold_total', 0) or 0) + qty
            self._log(self._fmt('[LADDER-EXIT FILLED] rung#{} {} sh at Y{:.2f}; '
                      '{} sh remain', index, qty, price, st['base_can_use']))
            return True
        self._log(self._fmt('[LADDER-EXIT NO-FILL] rung#{} status={} delta={}',
                  index, status, delta))
        return False

    def _run_inner_state_machine(self, price, now_ts):
        """内层 v0562 状态机：IDLE/SPIKING/SOLD/DIPPING/BT_*。"""
        if self._try_ladder_exit(price):
            return
        fstate = self.st.get('fstate', STATE_IDLE)
        signal = self.st.get('daily_signal')
        do_short = self.st.get('do_short', False)
        do_long = self.st.get('do_long', False)

        if fstate == STATE_IDLE and (not signal or (not do_short and not do_long)):
            if now_ts - self._last_heartbeat >= 300:
                self._last_heartbeat = now_ts
                self._file_log(self._fmt('[STANDBY] Y{:.2f} no trade direction', price))
            return

        if fstate == STATE_IDLE:
            self._handle_idle(price)
        elif fstate == STATE_SPIKING:
            self._handle_spiking(price)
        elif fstate == STATE_SOLD:
            self._handle_sold(price)
        elif fstate == STATE_DIPPING:
            self._handle_dipping(price)
        elif fstate == STATE_BT_DIPPING:
            self._handle_bt_dipping(price)
        elif fstate == STATE_BT_BOUGHT:
            self._handle_bt_bought(price)
        elif fstate == STATE_BT_SPIKING:
            self._handle_bt_spiking(price)

        if self.st['fstate'] in (STATE_SOLD, STATE_DIPPING):
            self.st['sell_elapsed_bars'] = self.st.get('sell_elapsed_bars', 0) + 1
        now = cfg.now_hms()
        if (self.st.get('fstate') == STATE_DONE and
                now < '14:57:00'):
            self._try_resume(now_ts)

    # ═══ 主循环 ═══

    def run(self):
        self._init_state()
        self._log('[START] {} {}'.format(
            self.version, 'SIGNAL' if self.dry_run else 'LIVE'))
        self._log_instrument_rules()
        today = datetime.now().strftime('%Y%m%d')
        if not self.portfolio.is_trading_day(today, self.stock_qmt):
            self._log_market_closed_once(today)

        try:
            while self._running:
                now = cfg.now_hms()
                now_ts = _time.time()
                today = datetime.now().strftime('%Y%m%d')
                period = self._detect_period(now)

                if not self.portfolio.is_trading_day(today, self.stock_qmt):
                    self._log_market_closed_once(today)
                    (yield 30)
                    continue

                # ── 盘后首次进入：打收市摘要 ──
                if period == self._PERIOD_POST_MARKET:
                    tick_result = self._get_tick_price()
                    tick_data = tick_result[0] or {}
                    yield from self._handle_post_market(
                        tick_data, now_ts, today, now)
                    continue

                # ── 盘前：等 init ──
                if period == self._PERIOD_PRE_MARKET:
                    yield from self._handle_pre_market(now_ts, today)
                    continue

                # 日线初始化失败时只定时重试，绝不允许不完整的
                # daily_signal 进入触发价计算或任何下单路径。
                if not self._try_daily_init(now_ts, today):
                    (yield 1)
                    continue

                # ── 以下时段需要 tick 数据 ──
                tick_result = self._get_tick_price()
                tick_data = tick_result[0]
                price = tick_result[1]
                if price <= 0:
                    (yield 1)
                    continue

                # ── 午休：只打快照 ──
                if period == self._PERIOD_LUNCH:
                    yield from self._handle_lunch(now_ts)
                    continue

                if not self._tick_is_current(tick_data, today, now_ts):
                    (yield 1)
                    continue

                if not self._consume_tick(tick_data):
                    (yield 0.5)
                    continue

                # ── 尾盘：正常信号平仓 ──
                if period == self._PERIOD_LATE:
                    yield from self._handle_late(tick_data, price, now_ts)
                    continue

                # ── 上午盘 / 下午盘：交易 ──
                if period == self._PERIOD_MORNING:
                    yield from self._handle_morning(tick_data, price, now_ts)
                elif period == self._PERIOD_AFTERNOON:
                    yield from self._handle_afternoon(tick_data, price, now_ts)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            self._log('[ERROR] {}'.format(e))
            _traceback.print_exc()
        finally:
            if self.st.get('fstate', '') in (STATE_SOLD, STATE_DIPPING):
                self._log('[WARN] position not bought back')
            self._log('[STOP] {} v0645 cum {} days gross~Y{:,.0f}'.format(
                self.stock_name, self.total_t_days, self.total_pnl))

    def _heartbeat(self, price):
        """每分钟的状态监控：当前状态 + 距离下一步的幅度 + 触发条件。"""
        st = self.st
        self._log_net_attribution(price)
        fs = st.get('fstate', STATE_IDLE)
        if fs in (STATE_IDLE, STATE_DONE):
            self._log_next_t_entry_plan(
                price, max(0.0, float(st.get('avail_cash', 0) or 0)),
                max(0, int(st.get('base_can_use', 0) or 0)))
        risk_on = st.get('risk_on', True)
        position_peak = st.get('risk_position_peak', 0)
        market_peak = st.get('risk_market_peak', 0)
        atr = st.get('risk_atr', 0)
        stop = position_peak - RISK_K_ATR * atr if atr > 0 else 0
        ma20 = st.get('risk_ma20', 0)

        self._log(self._fmt('[HB] {} Y{:.2f} | risk-observe={} transition={} votes={}/3 '
                       'confirm={}/{}',
                           fs, price, 'ON' if risk_on else 'OFF',
                           st.get('risk_transition_status', ''),
                           st.get('risk_entry_vote_count', 0),
                           st.get('risk_entry_confirmation_streak', 0),
                           RISK_ENTRY_CONFIRM_DAYS))

        # ── 距离关键价格 ──
        if atr > 0:
            d_stop = price - stop
            d_ma20 = price - ma20
            self._log(self._fmt('  epoch-peak Y{:.2f} stop Y{:.2f} ({:+.1f}) '
                           'MA20 Y{:.2f} ({:+.1f}) | market-peak Y{:.2f}',
                               position_peak, stop, d_stop, ma20, d_ma20,
                               market_peak))

        # ── 内层状态 ──
        signal = st.get('daily_signal') or {}
        if fs == STATE_IDLE:
            parts = []
            if st.get('do_short'):
                st_trig = self._rev_sell_trigger()
                if price >= st_trig:
                    parts.append(self._fmt('REV-T: exceeded Y{:.2f}', st_trig))
                else:
                    parts.append(self._fmt('REV-T: +Y{:.2f} to Y{:.2f}',
                        st_trig - price, st_trig))
            else:
                parts.append('REV-T: off ({})'.format(
                    self._short_block_reason()))
            if st.get('do_long'):
                bt = signal.get('buy_trigger', 0)
                if price <= bt:
                    parts.append(self._fmt('FWD-T: reached Y{:.2f}', bt))
                else:
                    parts.append(self._fmt('FWD-T: -Y{:.2f} to Y{:.2f}',
                        price - bt, bt))
            else:
                parts.append('FWD-T: off ({})'.format(
                    st.get('long_reason', 'unknown')))
            self._log('  {}'.format(' | '.join(parts)))
        elif fs == STATE_SPIKING:
            pk = st.get('peak_price', 0)
            pb = (pk - price) / pk * 100 if pk > 0 else 0
            confirmation = st.get('short_arm_trigger', self._rev_sell_trigger())
            sell_after = self._price(pk * (1.0 - SHORT_CONFIRM_MIN_PULLBACK_PCT), 'floor')
            self._log(self._fmt('  REV-T tracking: confirmation Y{:.2f}, peak Y{:.2f}, '
                      'pullback {:.2f}%/{:.2f}%, sell after <= Y{:.2f}; '
                      'checks {}/{}',
                          confirmation, pk, pb, SHORT_CONFIRM_MIN_PULLBACK_PCT * 100,
                          sell_after, st.get('short_arm_bars', 0), SHORT_CONFIRM_MIN_BARS))
        elif fs in (STATE_SOLD, STATE_DIPPING):
            sp = st.get('sell_fill_price', 0)
            bt = st.get('buyback_target', 0)
            if sp > 0:
                self._log(self._fmt('  REV-T: sold Y{:.2f} {:+.1f}% buyback Y{:.2f}',
                    sp, (price - sp) / sp * 100, bt))
        elif fs == STATE_BT_DIPPING:
            dip = st.get('bt_dip_price', price)
            bounce = (price - dip) / dip * 100 if dip > 0 else 0
            self._log(self._fmt('  FWD-T: dip Y{:.2f} bounce {:.2f}%', dip, bounce))
        elif fs == STATE_BT_BOUGHT:
            bp = st.get('bt_buy_fill_price', 0)
            target = st.get('bt_sellback_target', 0)
            if bp > 0:
                self._log(self._fmt('  FWD-T: bought Y{:.2f} {:+.1f}% sellback Y{:.2f}',
                    bp, (price - bp) / bp * 100, target))
        elif fs == STATE_BT_SPIKING:
            pk = st.get('bt_sell_peak_price', price)
            pb = (pk - price) / pk * 100 if pk > 0 else 0
            self._log(self._fmt('  FWD-T: peak Y{:.2f} pullback {:.2f}%', pk, pb))
        elif fs == STATE_DONE:
            # T 周期已结束：显示下次触发价和容量状态
            next_trig = self._rev_sell_trigger()
            sellable = int(st.get('base_can_use', 0))
            cash = self._available_cash()
            gap = next_trig - price if next_trig > 0 and price > 0 else 0
            self._log(self._fmt('  T-DONE | next confirmation Y{:.2f} ({:+.1f}) | '
                          'sellable={} cash=Y{:.0f}',
                              next_trig, gap, sellable, cash))

    def _print_post_market(self, price, close_date, close_source):
        """盘后收市摘要：周期止损、多票回场、账户与内层状态。"""
        st = self.st
        self._log_net_attribution(price)
        risk_on = st.get('risk_on', True)
        exit_s = st.get('risk_exit_signal', False)
        entry_s = st.get('risk_entry_signal', False)
        position_peak = st.get('risk_position_peak', 0)
        market_peak = st.get('risk_market_peak', 0)
        atr = st.get('risk_atr', 0)
        stop = position_peak - RISK_K_ATR * atr if atr > 0 else 0
        ma20 = st.get('risk_ma20', 0)
        base_shares = st.get('base_shares', 0)
        avail_cash = st.get('avail_cash', 0)
        flips = st.get('_risk_flip_count', 0)
        day_pnl = st.get('day_pnl', 0)
        votes = st.get('risk_entry_votes') or {}
        vote_count = st.get('risk_entry_vote_count', 0)
        vote_streak = st.get('risk_entry_confirmation_streak', 0)

        self._log(self._fmt('[CLOSE] date={} Y{:.2f} source={} | risk-observe={} '
                  'exit={} reentry={} | flips={}',
                      close_date, price, close_source,
                      'ON' if risk_on else 'OFF', exit_s, entry_s, flips))
        self._log(self._fmt('[ANCHORS] epoch-peak Y{:.2f} stop Y{:.2f} ATR {:.2f} | '
                  'market-peak(observe-only) Y{:.2f} | MA20 Y{:.2f}',
                      position_peak, stop, atr, market_peak, ma20))
        self._log('[VOTES] above-MA20={} MA20-rising={} short-breakout={} '
                  '=> {}/3; confirm {}/{}'.format(
                      votes.get('above_ma20', False),
                      votes.get('ma20_rising', False),
                      votes.get('short_breakout', False),
                      vote_count, vote_streak, RISK_ENTRY_CONFIRM_DAYS))
        if risk_on:
            self._log('[NEXT-DAY] 观察当前持仓周期峰值止损；不参与实盘')
        else:
            self._log('[NEXT-DAY] 观察回场条件：至少 {}/3 票并连续 {} 日；'
                      '不参与实盘'.format(
                RISK_ENTRY_MIN_VOTES, RISK_ENTRY_CONFIRM_DAYS))

        # ── 账户 ──
        self._log('[ACCOUNT] {} sh | cash Y{:,} | day PnL Y{:,.0f}'.format(
            base_shares, int(avail_cash), day_pnl))

        # ── 内层状态 ──
        fs = st.get('fstate', STATE_IDLE)
        if fs in (STATE_SOLD, STATE_DIPPING):
            sp = st.get('sell_fill_price', 0)
            self._log(self._fmt('[INNER] {} | 卖出价 Y{:.2f} → 待买回', fs, sp))
        elif fs in (STATE_BT_BOUGHT, STATE_BT_SPIKING):
            bp = st.get('bt_buy_fill_price', 0)
            target = st.get('bt_sellback_target', 0)
            self._log(self._fmt('[INNER] {} | 买入价 Y{:.2f} → 目标 Y{:.2f}', fs, bp, target))
        elif fs == STATE_IDLE:
            self._log('[INNER] IDLE | 下一个触发: {}'.format(
                self._fmt('REV-T confirmation Y{:.2f}', self._rev_sell_trigger())
                if st.get('do_short') else '无 (REV-T blocked)'))
        else:
            self._log('[INNER] {}'.format(fs))


class SymbolConnector:
    def __init__(self, shared, stock_qmt):
        self.shared = shared
        self.stock_qmt = stock_qmt
        self.refresh_daily_cache()

    def __getattr__(self, name):
        return getattr(self.shared, name)

    def refresh_daily_cache(self):
        self._daily_data_cache = None
        self._daily_raw_cache = None
        self._daily_snapshot_meta = None

    def load_daily_snapshot(self, *args, **kwargs):
        kwargs['stock_code'] = self.stock_qmt
        kwargs['align_leading_window'] = True
        return MiniQMTConnector.load_daily_snapshot(self, *args, **kwargs)


class PortfolioRunner:
    """One cooperative scheduler with isolated state per account holding."""

    def __init__(self, dry_run=True):
        self.dry_run = dry_run
        self.conn = MiniQMTConnector()
        self.runners = {}
        self.tasks = {}
        self.last_refresh = None
        self.order_uncertain = False
        self.manual_review = {}
        self.position_reconcile_required = set()
        self.own_order_ids = set()
        self._trading_day_cache = {}
        self._trading_day_checked_at = {}
        self._calendar_date = None
        self._last_scheduler_tick = None
        self._last_scheduler_wall = ''
        self._last_portfolio_heartbeat = None
        self._last_seed_scan = None
        self.seed = None
        self._seed_selector = None
        self._seed_selection_generation = None
        self._seed_candidate_queue = []
        self._seed_atr_cache = {}

    def is_trading_day(self, today, stock_qmt=''):
        """Use QMT's exchange calendar and fail closed when it is unavailable."""
        market = stock_qmt.split('.')[-1] if '.' in stock_qmt else 'SH'
        key = (today, market)
        now = _time.monotonic()
        if key in self._trading_day_cache:
            if self._trading_day_cache[key]:
                return True
            if now - self._trading_day_checked_at[key] < TRADING_CALENDAR_RETRY_SEC:
                return False
        previous = self._trading_day_cache.get(key)
        normalized = []
        try:
            dates = self.conn.xtdata.get_trading_dates(
                market, start_time='', end_time=today, count=1)
            normalized = [_normalize_trade_date(value) for value in (dates or [])]
            result = bool(normalized and normalized[-1] == today)
        except Exception as error:
            result = False
            _log('[TRADING-CALENDAR-ERROR] date={} market={} {}; fail-closed'.format(
                today, market, error))
        self._trading_day_cache[key] = result
        self._trading_day_checked_at[key] = _time.monotonic()
        if not result:
            _log('[TRADING-CALENDAR-WAIT] date={} market={} returned={} '
                 'trading_day=False retry={}s; fail-closed'.format(
                     today, market, normalized, int(TRADING_CALENDAR_RETRY_SEC)))
        elif previous is False:
            _log('[TRADING-CALENDAR-RECOVERED] date={} market={} '
                 'trading_day=True'.format(today, market))
        return result

    def _portfolio_trading_day(self, today):
        code = next(iter(self.runners), '000001.SH')
        return self.is_trading_day(today, code)

    def _observe_date_rollover(self, today):
        if self._calendar_date is None:
            self._calendar_date = today
            return
        if self._calendar_date == today:
            return
        old = self._calendar_date
        self._calendar_date = today
        trading_day = self._portfolio_trading_day(today)
        _log('[DATE-ROLLOVER] old={} new={} trading_day={}'.format(
            old, today, trading_day))

    def _observe_scheduler(self, now, wall_now):
        if self._last_scheduler_tick is not None:
            elapsed = now - self._last_scheduler_tick
            if elapsed >= SCHEDULER_LAG_WARN_SEC:
                _log('[SCHEDULER-LAG] elapsed={:.1f}s previous={} current={}; '
                     'host suspension or blocking call detected'.format(
                         elapsed, self._last_scheduler_wall, wall_now))
        self._last_scheduler_tick = now
        self._last_scheduler_wall = wall_now

    def _emit_liveness_heartbeat(self, now, today, now_hms, trading_day):
        if (self._last_portfolio_heartbeat is not None and
                now - self._last_portfolio_heartbeat < PORTFOLIO_HEARTBEAT_SEC):
            return
        self._last_portfolio_heartbeat = now
        state = ('TRADING-DAY' if now_hms <= '15:00:00' else 'POST-MARKET') if trading_day else 'MARKET-CLOSED'
        _log('[PORTFOLIO-HB] date={} time={} trading_day={} state={} '
             'runners={} interval={}s'.format(
                 today, now_hms, trading_day, state, len(self.runners),
                 int(PORTFOLIO_HEARTBEAT_SEC)))
        self._log_trading_plan_status(today, now_hms, trading_day)
        try:
            asset = self.conn.trader.query_stock_asset(self.conn._account_obj)
            equity = float(getattr(asset, 'total_asset', 0) or 0)
            cash = float(getattr(asset, 'cash', 0) or 0)
            if not math.isfinite(equity) or equity <= 0 or not math.isfinite(cash):
                raise ValueError('invalid broker equity snapshot')
            _log('[ACCOUNT-SNAPSHOT] broker-equity={:.2f} cash={:.2f}; snapshot only, '
                 'not a flow-adjusted return; T-NET-EST is separate own-fill attribution'.format(equity, cash))
        except Exception as error:
            _log('[ACCOUNT-SNAPSHOT-WAIT] {}'.format(error))

    def _log_trading_plan_status(self, today, hms, trading_day):
        if self.seed is None:
            return
        if self.seed.pending:
            pending = self.seed.pending
            status = '跟踪建仓委托 {} {}股 限价{:.2f}元，等待柜台确认，不重发'.format(
                pending['code'], pending['shares'], pending['limit_price'])
        elif not SEED_SELECTION_ENABLED:
            status = '建仓已关闭；仅管理现有持仓'
        elif not trading_day:
            status = '非交易日，等待下一个交易日'
        elif not '09:45:00' <= hms <= '14:00:00' or '11:30:00' <= hms < '13:00:00':
            status = '不在建仓时段；仅09:45—11:30、13:00—14:00可建仓'
        elif self.order_uncertain:
            status = '账户委托结果未确认，暂停新增交易'
        elif any(runner.has_open_legs() for runner in self.runners.values()):
            status = '等待现有做T周期闭合，再考虑建仓'
        else:
            selection = self._seed_selector.snapshot(today) if self._seed_selector else None
            if selection is None:
                status = '等待后台选股完成或有效结果；尚无可执行建仓计划'
            else:
                codes = self._seed_candidate_queue
                status = '有效候选{}只；待复核队列{}只，优先{}'.format(
                    len(selection['codes']), len(codes), ','.join(codes[:5]) or '无')
        baseline = self.seed.state['baseline_cash']
        budget = ('尚未锁定基准现金' if baseline is None else
                  '计划上限{:.2f}元，剩余额度{:.2f}元'.format(
                      baseline * SEED_TOTAL_CASH_FRACTION,
                      max(0.0, baseline * SEED_TOTAL_CASH_FRACTION - self.seed.state['spent'])))
        _log('[交易计划] 模式={} 账号={} | 建仓总额≤{:.0%} 单只≤{:.0%} | {} | {}'.format(
            'SIGNAL不下单' if self.dry_run else 'LIVE', ACCOUNT,
            SEED_TOTAL_CASH_FRACTION, SEED_SYMBOL_CASH_FRACTION, budget, status))

    def reserved_cash(self, exclude):
        reserve = 0.0
        for code, runner in self.runners.items():
            if code == exclude:
                continue
            reserve += sum(p * s for p, s in runner.st.get('short_legs', []))
        return reserve * 1.01

    def _prepare_trading_day(self):
        today = datetime.now().strftime('%Y%m%d')
        now_ts = _time.time()
        for runner in list(self.runners.values()):
            runner._try_daily_init(now_ts, today)

    def save_checkpoint(self, force=False, settled=False):
        return None

    def _open_seed_manager(self):
        if len(set(SEED_STOCK_POOL)) != len(SEED_STOCK_POOL):
            raise ValueError('duplicate seed stock codes')
        for code in SEED_STOCK_POOL:
            if not is_main_board(code):
                raise ValueError('seed universe must use main-board SH/SZ codes: ' + code)
        if not self.dry_run:
            client = getattr(self.conn.trader, 'client', None)
            if client is None or client.transport_name != 'pipe':
                raise RuntimeError('v0645 live entry requires the Pipe bridge')
            ping = client.call('ping')
            if (not ping.get('pong') or str(ping.get('account_id')) != str(ACCOUNT)
                    or ping.get('allow_order_methods') is not True):
                raise RuntimeError('bridge account/order permission handshake failed')
        journal = ExecutionJournal(
            os.path.join(os.path.dirname(__file__), 'state', 'seed_v0624_{}.json'.format(ACCOUNT)), ACCOUNT)
        self.seed = SeedPositionManager(
            journal, SeedPolicy(SEED_TOTAL_CASH_FRACTION, SEED_SYMBOL_CASH_FRACTION,
                                minimum_free_cash=SEED_MINIMUM_FREE_CASH),
            self.dry_run, _log)
        self._seed_selector = SeedSelectionWorker(self._seed_selection_data, _log, SEED_STOCK_POOL,
                                                  minimum_coverage=SEED_MINIMUM_COVERAGE, log_candidates=False)
        _log('[SEED-START] pool={} total={:.0%} each={:.0%} mode={}; '
             'v11 MA5-discount>=3% MA20-support ATR14>=7%; auto-main-board if pool empty'.format(
                 SEED_STOCK_POOL, SEED_TOTAL_CASH_FRACTION,
                 SEED_SYMBOL_CASH_FRACTION, 'SIGNAL' if self.dry_run else 'LIVE'))
        _log('[交易计划-规则] 自动选股：主板非ST，现价<动态MA5×97%、>动态MA20、'
             'ATR14≥7%；扣除做T预留后可用现金≥{:,.0f}元；09:45—14:00排除午休；'
             '100股取整，建仓成交后遵守T+1。'.format(SEED_MINIMUM_FREE_CASH))

    @staticmethod
    def _seed_selection_data():
        from bigqmt_signal_trader.xtquant_compat import BigQmtRpcClient, BigQmtXtData
        client = BigQmtRpcClient(
            account_id=ACCOUNT, transport='pipe', timeout_seconds=8,
            redis_config={'redis_enabled': False, 'formula_server': {'enabled': False}})
        return BigQmtXtData(client)

    @staticmethod
    def _seed_field(row, name):
        return row.get(name) if isinstance(row, dict) else getattr(row, name, None)

    def _seed_submit(self, code, quantity, price, remark):
        from xtquant import xtconstant
        return self.conn.trader.order_stock(
            self.conn._account_obj, code, xtconstant.STOCK_BUY, quantity,
            xtconstant.FIX_PRICE, price, 'DayT_v0645_SEED', remark)

    def _log_seed_candidates(self, candidates, cash, reserved, held, active, t_open, trading_day, hms):
        reasons = {
            'outside entry session': '建仓时段外',
            'unresolved or active account order': '账户有未完成委托',
            'already held or attempted': '已持仓或已有建仓尝试',
            'invalid price/cash': '报价或资金不可用',
            'available cash below seed minimum': '扣除做T预留后可用现金 {:.2f} 元，低于 {:,.0f} 元'.format(
                max(0.0, cash - reserved), self.seed.policy.minimum_free_cash),
            'selection or price condition not met': '参考限价未通过筛选或追价检查',
            'budget insufficient for 100 shares including costs': '预算不足一手（含费用）',
        }
        for rank, candidate in enumerate(candidates, 1):
            price = candidate['limit_price']
            plan = self.seed.plan(candidate['code'], price, candidate['last_close'], cash, reserved,
                                  held, active, candidate['limit_matches'], trading_day, hms)
            reason = plan['reason']
            status = '已有做T周期，等待结束' if t_open else '等待下单前复核'
            if reason:
                status = reasons.get(reason, reason)
            _log('[SEED-CANDIDATES] {}/{} {} {} | 筛选价 {:.2f} MA5 {:.2f} MA20 {:.2f} '
                 '偏离 {:+.2f}% ATR14 {:.2f}% | 参考限价 {}，现金预算 {:.2f} 元，'
                 '现金允许最多 {} 股，预估占用 {:.2f} 元 | {}'.format(
                     rank, len(candidates), candidate['code'], candidate['name'], candidate['price'],
                     candidate['ma5'], candidate['ma20'], candidate['gap_pct'], candidate['atr_percent'],
                     '{:.2f} 元'.format(price) if price else '待报价', plan['budget'], plan['shares'],
                     plan['estimated_cost'], status))

    def _seed_risk_share_cap(self, atr, positions, cash, reserved, today):
        if not math.isfinite(atr) or atr <= 0:
            return 0
        baseline = self.seed.state['baseline_cash']
        if baseline is None:
            baseline = cash - reserved
        if not math.isfinite(baseline) or baseline <= 0:
            return 0

        risk_used = 0.0
        for position in positions:
            quantity = int(self._seed_field(position, 'volume'))
            if quantity < 0:
                return 0
            if quantity == 0:
                continue
            code = str(self._seed_field(position, 'stock_code') or '')
            held_atr = self._seed_held_atr(code, today)
            if held_atr is None:
                _log('[SEED-RISK] {} missing completed daily ATR'.format(code))
                return 0
            risk_used += quantity * held_atr

        risk_room = min(baseline * SEED_SYMBOL_ATR_FRACTION,
                        baseline * SEED_PORTFOLIO_ATR_FRACTION - risk_used)
        return math.floor(max(0.0, risk_room) / (atr * 100)) * 100

    def _seed_held_atr(self, code, today):
        if not code:
            return None
        tick = self.conn.get_full_tick([code]).get(code) or {}
        last_close = float(tick.get('lastClose') or 0)
        if not math.isfinite(last_close) or last_close <= 0:
            return None
        cached = self._seed_atr_cache.get(code)
        if cached is not None and cached[:2] == (today, last_close):
            return cached[2]
        daily = self.conn.load_daily_snapshot(
            60, today=today, tick_last_close=last_close,
            tick_time=tick.get('time') or tick.get('timetag'),
            retries=1, retry_delay=0.0, stock_code=code, align_leading_window=True)
        completed = _completed_rows(daily.get('adjusted') if daily else None, today)
        candidate = calculate_ma_candidate(completed, last_close)
        if candidate is None or not math.isfinite(candidate['atr14']):
            return None
        atr = candidate['atr14']
        self._seed_atr_cache[code] = (today, last_close, atr)
        return atr

    def _scan_seed(self, now, wall, trading_day):
        interval = 2.0 if self.seed.pending else SEED_SCAN_SEC
        if self._last_seed_scan is not None and now - self._last_seed_scan < interval:
            return
        self._last_seed_scan = now
        today = wall.strftime('%Y%m%d')
        hms = wall.strftime('%H:%M:%S')
        try:
            raw_orders = self.conn.trader.query_stock_orders(
                self.conn._account_obj, cancelable_only=False)
            if raw_orders is None:
                raise RuntimeError('orders query returned None')
            fields = ('order_id', 'stock_code', 'order_remark', 'order_type',
                      'order_volume', 'order_status', 'traded_volume', 'traded_price')
            orders = [{field: self._seed_field(row, field) for field in fields}
                      for row in raw_orders]
            self.seed.reconcile(orders, wall.timestamp(), today, self.conn.cancel_order)
            if (not SEED_SELECTION_ENABLED or self.seed.pending or self.order_uncertain or self.manual_review
                    or self.position_reconcile_required
                    or not trading_day or not '09:45:00' <= hms <= '14:00:00'
                    or '11:30:00' <= hms < '13:00:00'):
                return
            self._seed_selector.request(today)
            selection = self._seed_selector.snapshot(today)
            if selection is None:
                _log('[SEED-WAIT] background selection not yet ready or stale')
                return
            new_selection = self._seed_selection_generation != selection['completed_at']
            if new_selection:
                self._seed_selection_generation = selection['completed_at']
                self._seed_candidate_queue = list(selection['codes'])
            if not self._seed_candidate_queue:
                _log('[SEED-WAIT] no remaining v11 candidates in current scan')
                return
            t_open = any(runner.has_open_legs() for runner in self.runners.values())
            active = any(int(row['order_status']) not in TERMINAL_ORDER_STATUSES for row in orders)
            blocked = ('existing T cycle must close before seed admission' if t_open
                       else 'account has an active order' if active else '')
            if blocked and not new_selection:
                _log('[SEED-WAIT] ' + blocked)
                return
            positions = self.conn.trader.query_stock_positions(self.conn._account_obj)
            asset = self.conn.trader.query_stock_asset(self.conn._account_obj)
            if positions is None or asset is None:
                raise RuntimeError('missing fresh account snapshot')
            if str(self._seed_field(asset, 'account_id')) != str(ACCOUNT):
                raise RuntimeError('seed asset account mismatch')
            cash = float(self._seed_field(asset, 'cash'))
            held = set()
            for row in positions:
                volume = int(self._seed_field(row, 'volume'))
                code = str(self._seed_field(row, 'stock_code') or '')
                if volume < 0 or not code:
                    raise RuntimeError('invalid position snapshot')
                if volume > 0:
                    held.add(code)
            if float(self._seed_field(asset, 'market_value') or 0) > 0 and not held:
                raise RuntimeError('empty positions conflict with positive account market value')
            reserved = self.reserved_cash(None)
            if new_selection:
                self._log_seed_candidates(selection['coverage'].get('candidates', ()), cash, reserved, held,
                                          active, t_open, trading_day, hms)
            if blocked:
                _log('[SEED-WAIT] ' + blocked)
                return
            selected_codes = []
            while self._seed_candidate_queue:
                code = self._seed_candidate_queue.pop(0)
                if code not in held and code not in self.seed.state['attempts']:
                    selected_codes.append(code)
                    break
            # Revalidate one ranked candidate per tick, never loop over the full
            # market on the trading scheduler's main thread.
            for code in selected_codes:
                tick = self.conn.get_full_tick([code]).get(code) or {}
                stamp = tick_timestamp(tick)
                if stamp is None or not 0 <= wall.timestamp() - stamp <= 10:
                    _log('[SEED-SKIP] {} stale/missing tick timestamp'.format(code))
                    continue
                if float(tick.get('volume') or 0) <= 0:
                    continue
                rules = self.conn.xtdata.get_instrument_detail(code)
                name = str(rules.get('InstrumentName') or '')
                if not name or 'ST' in name.upper() or '退' in name:
                    _log('[SEED-SKIP] {} unsupported/missing instrument name'.format(code))
                    continue
                asks = tick.get('askPrice')
                ask = float(asks[0]) if asks is not None and len(asks) else 0.0
                last_close = float(tick.get('lastClose') or 0)
                price = bounded_buy_limit(ask, 0.0, rules)
                if price <= 0 or price >= float(rules.get('UpStopPrice') or 0):
                    continue
                daily = self.conn.load_daily_snapshot(
                    60, today=today, tick_last_close=last_close,
                    tick_time=tick.get('time') or tick.get('timetag'),
                    retries=1, retry_delay=0.0, stock_code=code,
                    align_leading_window=True)
                frame = daily.get('adjusted') if daily else None
                completed_rows = _completed_rows(frame, today)
                if len(completed_rows) < 60:
                    continue
                # Daily RPC can take seconds. Recheck the quote AFTER that call
                # and refresh cash/positions/orders immediately before admission.
                current = datetime.now()
                if current.strftime('%Y%m%d') != today:
                    return
                tick = self.conn.get_full_tick([code]).get(code) or {}
                stamp = tick_timestamp(tick)
                if stamp is None or not 0 <= current.timestamp() - stamp <= 10:
                    continue
                asks = tick.get('askPrice')
                ask = float(asks[0]) if asks is not None and len(asks) else 0.0
                price = bounded_buy_limit(ask, 0.0, rules)
                if price <= 0 or price >= float(rules.get('UpStopPrice') or 0):
                    continue
                fresh_close = float(tick.get('lastClose') or 0)
                if fresh_close != last_close or float(tick.get('volume') or 0) <= 0:
                    continue
                candidate = calculate_ma_candidate(completed_rows, price)
                selection_ok = candidate is not None and candidate['matched']
                preview_cap = self._seed_risk_share_cap(
                    candidate['atr14'], positions, cash, reserved, today) if selection_ok else 0
                preview = self.seed.plan(
                    code, price, last_close, cash, reserved, held, active,
                    selection_ok, trading_day, current.strftime('%H:%M:%S'),
                    share_cap=preview_cap)
                self.seed.log_plan(preview)
                if candidate is not None:
                    ma5_ceiling = 0.97 * sum(row['close'] for row in completed_rows[-4:]) / 4.03
                    ma20_floor = sum(row['close'] for row in completed_rows[-19:]) / 19
                    _log('[建仓条件] {} 限价={:.2f}元 MA5={:.2f} MA20={:.2f} '
                         'ATR14={:.2f}% | 支撑要求价>{:.2f}，回调要求价<{:.2f}；'
                         '边界仅参考，下单按未四舍五入条件重验'.format(
                             code, price, candidate['ma5'], candidate['ma20'],
                             candidate['atr_percent'], ma20_floor, ma5_ceiling))
                if not selection_ok:
                    _log('[SEED-SKIP] {} no longer matches v11 at executable price'.format(code))
                    continue
                latest_asset = self.conn.trader.query_stock_asset(self.conn._account_obj)
                latest_positions = self.conn.trader.query_stock_positions(self.conn._account_obj)
                latest_orders = self.conn.trader.query_stock_orders(
                    self.conn._account_obj, cancelable_only=False)
                if latest_asset is None or latest_positions is None or latest_orders is None:
                    raise RuntimeError('missing pre-submit broker snapshot')
                if str(self._seed_field(latest_asset, 'account_id')) != str(ACCOUNT):
                    raise RuntimeError('pre-submit asset account mismatch')
                cash = float(self._seed_field(latest_asset, 'cash'))
                held = {str(self._seed_field(row, 'stock_code')) for row in latest_positions
                        if int(self._seed_field(row, 'volume')) > 0}
                if float(self._seed_field(latest_asset, 'market_value') or 0) > 0 and not held:
                    raise RuntimeError('pre-submit positions inconsistent with market value')
                active = any(int(self._seed_field(row, 'order_status')) not in
                             TERMINAL_ORDER_STATUSES for row in latest_orders)
                reserved = self.reserved_cash(None)
                share_cap = self._seed_risk_share_cap(
                    candidate['atr14'], latest_positions, cash, reserved, today)
                _log('[SEED-RISK] {} ATR14={:.4f} maximum={} shares'.format(
                    code, candidate['atr14'], share_cap))
                submit_time = datetime.now()
                if (submit_time.strftime('%Y%m%d') != today or
                        not 0 <= submit_time.timestamp() - stamp <= 10):
                    continue
                result = self.seed.admit(
                    code, price, last_close, cash, reserved, held, active,
                    selection_ok, trading_day, submit_time.timestamp(), today,
                    submit_time.strftime('%H:%M:%S'), self._seed_submit, share_cap=share_cap)
                _log('[SEED-CHECK] {} {}'.format(code, result))
                if self.seed.pending:
                    break
        except Exception as error:
            _log('[SEED-ERROR] {}; no new seed orders; pending intents retained'.format(error))

    def refresh_holdings(self, now):
        """Discover positive account holdings and add one independent runner each."""
        if (self.last_refresh is not None and
                now - self.last_refresh < PORTFOLIO_REFRESH_SEC):
            return
        self.last_refresh = now
        try:
            started = _time.monotonic()
            positions = self.conn.trader.query_stock_positions(
                self.conn._account_obj)
            elapsed = _time.monotonic() - started
            if elapsed >= SCHEDULER_LAG_WARN_SEC:
                _log('[HOLDINGS-LAG] elapsed={:.1f}s; account position query '
                     'blocked the cooperative scheduler'.format(elapsed))
            if positions is None:
                raise RuntimeError('position query returned None')
        except Exception as error:
            _log('[PORTFOLIO-ALERT] holdings query failed: {}'.format(error))
            return
        for position in positions:
            code = str(getattr(position, 'stock_code', '') or '')
            shares = int(getattr(position, 'volume', 0) or 0)
            if self.seed.filled_today(code, datetime.now().strftime('%Y%m%d')):
                continue
            if shares <= 0 or code in self.runners:
                continue
            if '.' not in code:
                _log('[PORTFOLIO-SKIP] missing exchange suffix: {}'.format(code))
                continue
            stock_name = str(getattr(position, 'stock_name', '') or code)
            runner = StrategyRunner(self, code, stock_name)
            self.runners[code] = runner
            self.tasks[code] = (runner.run(), 0.0)
            _log('[PORTFOLIO-ADD] {} {} shares={} lot={}'.format(
                code, stock_name, shares, runner.trade_lot))

    def _run_due_tasks(self, now):
        for code, (task, due) in list(self.tasks.items()):
            if now < due:
                continue
            set_global_conn(self.conn, self.dry_run)
            started = _time.monotonic()
            try:
                delay = next(task)
                finished = _time.monotonic()
                elapsed = finished - started
                if elapsed >= SCHEDULER_LAG_WARN_SEC:
                    _log('[WORKER-LAG] code={} elapsed={:.1f}s; inspect the '
                         'worker\'s latest market/account/data call'.format(
                             code, elapsed))
                next_due = finished + float(delay or 0.0)
                self.tasks[code] = (task, next_due)
            except StopIteration:
                del self.tasks[code]
                _log('[PORTFOLIO-ALERT] {} worker stopped; '
                     'inspect its error log'.format(code))

    def run(self):
        set_global_conn(self.conn, self.dry_run)
        try:
            if not self.conn.connect_data():
                _log('[PORTFOLIO-ERROR] market connection failed')
                return
            if not self.conn.connect_trade():
                _log('[PORTFOLIO-ERROR] account connection failed')
                return
            connected_account = str(
                getattr(self.conn._account_obj, 'account_id', '') or '')
            if connected_account and connected_account != str(ACCOUNT):
                _log('[PORTFOLIO-ERROR] connected account differs from configured account')
                return
            _log('[PORTFOLIO-START] v0645 multi-symbol account holdings; mode={} '
                 'risk=OBSERVE-ONLY REV-T-first={:.0f}% later=100%'.format(
                     'SIGNAL' if self.dry_run else 'LIVE',
                     REV_T_SELL_FRACTION * 100))
            self._open_seed_manager()
            while True:
                now = _time.monotonic()
                wall = datetime.now()
                today = wall.strftime('%Y%m%d')
                now_hms = wall.strftime('%H:%M:%S')
                self._observe_scheduler(now, wall.strftime('%Y-%m-%d %H:%M:%S'))
                self._observe_date_rollover(today)
                trading_day = self._portfolio_trading_day(today)
                self._emit_liveness_heartbeat(
                    now, today, now_hms, trading_day)
                self._scan_seed(now, wall, trading_day)
                self.refresh_holdings(now)
                self._run_due_tasks(now)
                _time.sleep(0.2)
        except (KeyboardInterrupt, SystemExit):
            _log('[PORTFOLIO-STOP] interrupted')
        finally:
            if self._seed_selector is not None:
                self._seed_selector.close()
            if self.seed is not None:
                self.seed.close()
            for task, _ in self.tasks.values():
                task.close()
            try:
                self.conn.disconnect()
            except Exception:
                pass


def source_fingerprint(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as source_file:
        for block in iter(lambda: source_file.read(65536), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    import argparse
    parser = argparse.ArgumentParser(
        description='v0645: ATR risk budget plus ladder exits')
    parser.add_argument('--mode', default='signal', choices=['signal', 'live'])
    args = parser.parse_args()
    logger = FileLogger('portfolio', version='v0645')
    set_logger(logger)
    try:
        source_path = os.path.abspath(__file__)
        _log('[POLICY] entry-risk-budget=REMOVED; position/cash/lot and net-cost checks retained; '
             'fees=ESTIMATES; adverse-bound=A{}xATR on open legs; cross-day cycle behavior unchanged'.format(
                 SELL_LEG_ADVERSE_ATR_MULT))
        _log('[SOURCE] path={} mtime={} sha256={}'.format(
            source_path,
            datetime.fromtimestamp(os.path.getmtime(source_path)).isoformat(),
            source_fingerprint(source_path)))
        if args.mode == 'live':
            print('LIVE: v0645 may BUY automatically selected main-board stocks and applies DayT to '
                  'account holdings. Account: {}'.format(ACCOUNT))
            print('Seed pool: {} | campaign cash cap: {:.0%} | per symbol: {:.0%}'.format(
                SEED_STOCK_POOL, SEED_TOTAL_CASH_FRACTION, SEED_SYMBOL_CASH_FRACTION))
            print('Empty pool = automatic HS main-board universe; selector enabled={}'.format(
                SEED_SELECTION_ENABLED))
            if input('Type yes to continue: ').strip().lower() != 'yes':
                return
        PortfolioRunner(dry_run=args.mode == 'signal').run()
    finally:
        logger.close()


if __name__ == '__main__':
    main()
