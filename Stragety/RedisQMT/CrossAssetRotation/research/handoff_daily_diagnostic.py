"""Replay daily approximations of v15 and v7 from frozen, validated QMT bars.

python -m Stragety.RedisQMT.CrossAssetRotation.research.handoff_daily_diagnostic
python -m Stragety.RedisQMT.CrossAssetRotation.research.handoff_daily_diagnostic --independent-years
Completed daily signals, next-open fills, no live calls.
"""

import argparse
import json
import math
from pathlib import Path

import pandas as pd

from .. import ETFTactical_v7_AnnualRiskBudget as long_policy
from .. import ETFTactical_v15_ProtectedMomentumHandoff as short_policy
from Stragety.RedisQMT.A144.core.dual_regime_execution import fee


ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / 'output/analysis/handoff_five_year_daily_20261125'
MINUTE = ROOT / 'output/analysis/etf_tactical_year_20261117'
CAPITAL = 90_000.
INDEX = '000905.SH'
WINDOWS = {'five_year': ('20211125', '20261124'), 'minute_overlap': ('20251117', '20261116')}
SCENARIOS = {'base': (.001, 1), 'stress': (.003, 2)}


def replay(daily, start, end, use_handoff, slip, fee_multiplier):
    dates = list(daily[INDEX].index)
    first = dates.index(start)
    last = dates.index(end)
    if first < 61:
        raise ValueError('Insufficient signal warmup')
    state = dict(cash=CAPITAL, positions={})
    curve = []
    fills = []
    pending = None
    for i in range(first, last + 1):
        day = dates[i]
        day_bars = {code: daily[code].iloc[i] for code in long_policy.CODES}
        prior = {code: daily[code].iloc[max(0, i - 61):i] for code in long_policy.CODES}

        if pending:
            side, code, reason, budget = pending
            opening = float(day_bars[code].open)
            price = round(opening * (1 + slip if side == 'BUY' else 1 - slip), 6)
            position = state['positions'].get(code)
            quantity = 0
            # Daily bars cannot verify opening queue/volume. Apply the original
            # 9.5% price gate as an opening-price proxy, keeping unfilled exits.
            if abs(opening / prior[code].close.iloc[-1] - 1) < .095:
                if side == 'BUY':
                    quantity = int(budget / price // 100) * 100
                    while quantity and quantity * price + fee(quantity * price, side, day, 'secondary') * fee_multiplier > budget:
                        quantity -= 100
                else:
                    quantity = position['quantity']
            if quantity:
                notional = quantity * price
                charge = fee(notional, side, day, 'secondary') * fee_multiplier
                if side == 'BUY':
                    state['cash'] -= notional + charge
                    state['positions'][code] = dict(quantity=quantity, bought=quantity,
                                                    buy_notional=notional, entry_index=i)
                else:
                    state['cash'] += notional - charge
                    del state['positions'][code]
                fills.append(dict(date=day, side=side, code=code, reason=reason, price=price,
                                  quantity=quantity, fee=charge, cash=state['cash']))
            if side == 'BUY' or quantity:
                pending = None

        handoff = short_policy.handoff_cash(state, day) if use_handoff else None
        reserve = handoff['reserve'] if handoff else 0.
        if state['cash'] < reserve - 1e-6:
            raise ValueError('Protected cash floor violated')
        policy = short_policy if handoff else long_policy
        index_window = daily[INDEX].close.iloc[i - 60:i]
        weak = index_window.iloc[-1] < index_window.mean()
        signals = policy.secondary_signals(prior, weak)
        equity = state['cash'] + sum(position['quantity'] * float(day_bars[code].close)
                                    for code, position in state['positions'].items())
        curve.append(dict(date=day, equity=equity, cash=state['cash'],
                          regime='short' if handoff else 'long'))
        stopped = False
        if not handoff:
            state['risk_day'] = day
            stopped = long_policy.update_risk(state, equity)
            if stopped:
                state.setdefault('risk_stop_signal', day)
        if state['positions']:
            code, position = next(iter(state['positions'].items()))
            exit_reason = ('portfolio-drawdown' if stopped else
                           policy.secondary_exit(position, signals[code], day_bars[code],
                                                 '145000', (i - position['entry_index']) * 240))
            if exit_reason and pending is None:
                pending = ('SELL', code, exit_reason, 0.)
        elif not stopped:
            for code, bar in day_bars.items():
                midpoint = (bar.high + bar.low) / 2
                if policy.secondary_entry(signals[code], bar, midpoint, '094000', True):
                    budget = min(state['cash'] - reserve, prior[code].amount.tail(20).mean() * .001)
                    pending = ('BUY', code, 'daily-close-confirmation', budget)
                    break

    expected = CAPITAL + sum((1 if fill['side'] == 'SELL' else -1) * fill['quantity'] * fill['price']
                             - fill['fee'] for fill in fills)
    if not math.isclose(state['cash'], expected, rel_tol=0., abs_tol=1e-6):
        raise ValueError('Cash ledger mismatch')
    frame = pd.DataFrame(curve)
    final = float(frame.equity.iloc[-1])
    high_water = frame.equity.cummax().clip(lower=CAPITAL)
    year_ends = frame.groupby(frame.date.str[:4]).equity.last()
    prior_year = year_ends.shift(1, fill_value=CAPITAL)
    summary = dict(start=start, end=end, sessions=len(frame), capital=CAPITAL, ending_equity=final,
                   return_pct=(final / CAPITAL - 1) * 100,
                   annualized_pct=((final / CAPITAL) ** (244 / len(frame)) - 1) * 100,
                   close_drawdown_pct=(1 - frame.equity / high_water).max() * 100,
                   annual_return_pct=((year_ends / prior_year - 1) * 100).to_dict(),
                   handoff=state.get('momentum_handoff'),
                   closed_trades=sum(fill['side'] == 'SELL' for fill in fills),
                   open_positions=list(state['positions']))
    return summary, frame, fills


def main(independent_years=False):
    source = json.loads((DATA / 'source.json').read_text(encoding='utf-8'))
    if source['period'] != '1d' or source['adjustment'] != 'none' or any(source['native_action_counts'].values()):
        raise ValueError('Unexpected data provenance or unmodeled corporate actions')
    daily = {}
    for code in long_policy.CODES + (INDEX,):
        frame = pd.read_csv(DATA / f'{code}.csv', dtype={'date': str}, index_col='date')
        if list(frame.index) != source['dates'] or not frame.gt(0).all().all():
            raise ValueError(f'Calendar mismatch or invalid daily bars for {code}')
        daily[code] = frame
    windows = WINDOWS
    if independent_years:
        dates = source['dates']
        windows = {}
        for year in range(2021, 2026):
            sessions = [day for day in dates if f'{year}1125' <= day <= f'{year + 1}1124']
            windows[f'independent_{year}_{year + 1}'] = (sessions[0], sessions[-1])
    results = {}
    for window, (start, end) in windows.items():
        for scenario, (slip, multiplier) in SCENARIOS.items():
            for version in ('v15', 'v7'):
                name = f'{window}_{scenario}_{version}'
                summary, curve, fills = replay(daily, start, end, version == 'v15', slip, multiplier)
                results[name] = summary
                curve.to_csv(DATA / f'{name}_equity.csv', index=False)
                (DATA / f'{name}_fills.json').write_text(json.dumps(fills, indent=2), encoding='utf-8')
            if window == 'minute_overlap':
                suffix = '_stress_doublefees' if scenario == 'stress' else ''
                path = MINUTE / f'handoff240_year_causal_capital90000{suffix}' / 'summary.json'
                exact = json.loads(path.read_text(encoding='utf-8'))
                if (exact['start'], exact['end']) != (start, end):
                    raise ValueError('The minute calibration window changed')
                results[f'minute_reference_{scenario}_v15'] = exact
    result_name = 'independent_year_results.json' if independent_years else 'results.json'
    (DATA / result_name).write_text(json.dumps(results, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(results, indent=2, allow_nan=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--independent-years', action='store_true',
                        help='Restart with initial capital and empty state in each of five annual windows')
    main(parser.parse_args().independent_years)
