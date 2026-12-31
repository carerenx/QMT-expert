"""Frozen QMT one-minute experiment with account-level reconciliation."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from .. import ETFRotation_v9_PeerBreadthStrength as policy
from ..ETFRotation_v10_OpeningRangeConfirmation import confirmed_execution
from ..ETFRotation_v11_ConcentratedTrendExit import fast_exit_targets
from ..ETFRotation_v12_IncumbentPersistence import persistent_targets
from ..ETFRotation_v13_DomesticRegimeRouting import DOMESTIC, domestic_regime
from ..core.halts import halted, regular_labels
from .year_data import ROOT
from Stragety.RedisQMT.SectorTrend.core.corporate_actions import (
    adjusted_daily, apply_actions, load_actions, receivable_value,
)

DATES = '20251117', '20261116'
CAPITAL = 90000.0
MINUTES = tuple(pd.date_range('09:31', '11:30', freq='min').strftime('%H%M%S')) + tuple(
    pd.date_range('13:01', '15:00', freq='min').strftime('%H%M%S'))
FIRST_EXECUTION = MINUTES.index('094600')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(include_high=False):
    daily, tape, hashes, sessions = {}, {}, {}, None
    for prefix, preflight in (('etf', 'etf'), ('sector', 'sector')):
        data = ROOT / f'output/analysis/{prefix}_year_{DATES[0]}_{DATES[1]}'
        manifest_file = data / 'manifest.json'
        manifest = json.loads(manifest_file.read_text())
        if not manifest['complete'] or len(manifest['sessions']) != 242:
            raise ValueError('Incomplete QMT annual manifest')
        dates = manifest['sessions']
        if (dates[0], dates[-1]) != DATES or (sessions is not None and sessions != dates):
            raise ValueError('ETF source calendars differ')
        sessions = dates
        hashes[str(manifest_file.relative_to(ROOT))] = sha(manifest_file)
        records = {(row['code'], row['date']): row for row in manifest['verified']}
        for code in manifest['codes']:
            path = ROOT / f'output/analysis/{preflight}_year_preflight_20261117/{code}_daily.pkl'
            if sha(path) != manifest['daily_hashes'][code]:
                raise ValueError('Daily file hash mismatch: ' + code)
            daily_frame = pd.read_pickle(path).sort_index()
            daily_frame.index = daily_frame.index.astype(str).str[:8]
            if list(daily_frame.loc[DATES[0]:DATES[1]].index) != sessions:
                raise ValueError('Daily session mismatch: ' + code)
            daily[code] = daily_frame
            for day in sessions:
                row = records[code, day]
                path = data / 'minutes' / f'{code}_{day}.pkl'
                if sha(path) != row['sha256']:
                    raise ValueError('Minute file hash mismatch: ' + str(path))
                real = pd.read_pickle(path)
                expected = [day + time for time in MINUTES]
                if list(real.index) != regular_labels(code, day):
                    raise ValueError('Wrong minute labels: ' + str(path))
                valid = np.asarray(pd.Index(expected).isin(real.index))
                if any(not halted(code, stamp) for stamp, present in zip(expected, valid) if not present):
                    raise ValueError('Unexpected gap: ' + str(path))
                frame = real.reindex(expected)
                if not np.isfinite(frame.loc[valid, ['open', 'high', 'close', 'volume']]).all().all():
                    raise ValueError('Nonfinite minute: ' + str(path))
                prior = float(daily_frame.loc[daily_frame.index < day].iloc[-1].close)
                close = frame.close.ffill().fillna(prior)
                if row.get('closing_mark_only'):
                    close.iloc[-1] = row['daily_close']
                tape[code, day] = (frame.open.to_numpy(), close.to_numpy(),
                                   frame.volume.fillna(0).to_numpy() * 100, valid)
                if include_high:
                    tape[code, day] += (frame.high.to_numpy(),)
        if prefix == 'sector':
            actions = load_actions(data)
            action_file = data / 'corporate_actions.json'
            hashes[str(action_file.relative_to(ROOT))] = sha(action_file)
        else:
            for name in ('commodity_native_actions.json', 'cross_native_actions_20261118.json'):
                action_file = data / name
                archive = json.loads(action_file.read_text())
                if any(archive['relevant'].values()):
                    raise ValueError('Unhandled overseas/commodity corporate action')
                hashes[str(action_file.relative_to(ROOT))] = sha(action_file)
    if set(daily) != set(policy.CODES) or len(tape) != len(policy.CODES) * 242:
        raise ValueError('Incomplete combined pool')
    return daily, tape, sessions, actions, hashes


def simulate(dataset, sessions, confirm, slip, fee_multiplier, output, opening_range=False,
             sleeves=2, fast_exit=False, incumbent=False, domestic_routing=False):
    daily, tape, _, actions, hashes = dataset
    state = {'cash': CAPITAL, 'positions': {}}
    positions = state['positions']
    fills, curves, selections = [], [], []
    prior_week = None
    prior_ranked = ()
    domestic_open = False
    market_states = []
    blocked_buys = 0
    for day in sessions:
        apply_actions(state, day, actions, daily)
        week = pd.Timestamp(day).isocalendar()[:2]
        rotate = week != prior_week
        prior_week = week
        history = adjusted_daily(daily, day, actions)
        for code, frame in history.items():
            if len(frame) < 61 or not (frame.close.tail(61) > 0).all():
                raise ValueError('Missing positive signal warmup: ' + code + ' ' + day)
        eligible = None
        if domestic_routing:
            domestic_open, breadth = domestic_regime(history, domestic_open)
            market_states.append(dict(day=day, domestic_open=domestic_open, above_ma60=breadth))
            if not domestic_open:
                eligible = set(policy.CODES) - DOMESTIC
        target_holdings = positions if eligible is None else positions.keys() & eligible
        targets = policy.targets(history, target_holdings, rotate, confirm, eligible)
        if fast_exit:
            targets = fast_exit_targets(targets, positions, history)
        if rotate:
            targets = targets[:sleeves]
            if incumbent:
                ranked = targets
                targets = persistent_targets(ranked, prior_ranked, target_holdings, history)
                prior_ranked = ranked
        if rotate:
            selections.append(dict(day=day, targets=targets))
        use = set(positions) | set(targets)
        today = {code: tape[code, day] for code in use}
        value = np.full(len(MINUTES), state['cash'] + receivable_value(state))
        for code, position in positions.items():
            value += position['quantity'] * today[code][1]
        sleeve = value[FIRST_EXECUTION - 1] / sleeves
        plan = {}
        for code in use:
            held = positions.get(code, {}).get('quantity', 0)
            if code not in targets:
                goal = 0
            elif rotate:
                reference = today[code][1][FIRST_EXECUTION - 1]
                goal = math.floor(sleeve / reference / 100) * 100
            else:
                goal = held
            if goal != held:
                plan[code] = goal - held
        end_execution = FIRST_EXECUTION + 15
        buy_from = {}
        if opening_range:
            for code, wanted in plan.items():
                if wanted <= 0:
                    continue
                _, close, volume, tradable, high = today[code]
                executable = confirmed_execution(high, close, volume, tradable, FIRST_EXECUTION, end_execution)
                if executable is None:
                    blocked_buys += 1
                    plan[code] = 0
                else:
                    buy_from[code] = executable
        for i in range(FIRST_EXECUTION, end_execution):
            for code in sorted(plan, key=lambda code: (plan[code] > 0, code)):
                wanted = plan[code]
                if not wanted or (wanted > 0 and i < buy_from.get(code, FIRST_EXECUTION)):
                    continue
                opening, close, prior_volume, tradable = today[code][:4]
                if not tradable[i] or not tradable[i - 1] or prior_volume[i - 1] <= 0:
                    continue
                side = 1 if wanted > 0 else -1
                price = opening[i] * (1 + side * slip)
                price = (math.ceil(price * 1000 - 1e-9) if side > 0 else math.floor(price * 1000 + 1e-9)) / 1000
                quantity = min(abs(wanted), int(prior_volume[i - 1] * .01 / 100) * 100)
                if side < 0:
                    quantity = min(quantity, positions[code]['quantity'])
                while quantity >= 100:
                    fees = fee_multiplier * max(5, quantity * price * .0001)
                    if side < 0 or quantity * price + fees <= state['cash']:
                        break
                    quantity -= 100
                if quantity < 100:
                    continue
                signed = quantity * side
                cash_delta = -signed * price - fees
                state['cash'] += cash_delta
                position = positions.setdefault(code, dict(quantity=0, bought=0))
                position['quantity'] += signed
                position['bought'] = position['quantity']
                if not position['quantity']:
                    positions.pop(code)
                plan[code] -= signed
                value[i:] += cash_delta + signed * close[i:]
                fills.append(dict(time=day + MINUTES[i], code=code, signed=signed,
                                  price=price, fee=fees, cash=state['cash']))
        curves.extend(zip((day + time for time in MINUTES), value))
    cash = CAPITAL - sum(row['signed'] * row['price'] + row['fee'] for row in fills)
    cash += sum(row['amount'] for row in state.get('dividend_payments', []))
    assert abs(cash - state['cash']) < 1e-6
    traded = Counter()
    for row in fills:
        traded[row['code']] += row['signed']
    for row in state.get('corporate_events', []):
        traded[row['code']] += row['quantity'] - row['previous_quantity']
    assert dict(+traded) == {code: pos['quantity'] for code, pos in positions.items()}
    end_mark = cash + receivable_value(state) + sum(pos['quantity'] * tape[code, sessions[-1]][1][-1]
                                                    for code, pos in positions.items())
    assert abs(end_mark - curves[-1][1]) < 1e-6
    equity = np.array([CAPITAL] + [value for _, value in curves])
    result = dict(start=sessions[0], end=sessions[-1], sessions=len(sessions), capital=CAPITAL,
                  final_equity=float(equity[-1]), net_return=float(equity[-1]/CAPITAL-1),
                  annualized=float((equity[-1]/CAPITAL)**(244/len(sessions))-1) if len(sessions) == 242 else None,
                  max_drawdown=float((1-equity/np.maximum.accumulate(equity)).max()), orders=len(fills),
                  peer_confirmation=confirm, slippage=slip, fee_multiplier=fee_multiplier, source_hashes=hashes)
    if opening_range:
        result.update(opening_range=True, unconfirmed_buy_plans=blocked_buys)
    if sleeves != 2 or fast_exit:
        result.update(sleeves=sleeves, fast_exit=fast_exit)
    if incumbent:
        result['incumbent_persistence'] = True
    if domestic_routing:
        result['domestic_open_sessions'] = sum(row['domestic_open'] for row in market_states)
    output.mkdir(parents=True, exist_ok=False)
    for name, row in [('result', result), ('selections', selections), ('state', state)]:
        (output / f'{name}.json').write_text(json.dumps(row, indent=2), encoding='utf-8')
    if domestic_routing:
        (output / 'market_states.json').write_text(json.dumps(market_states, indent=2), encoding='utf-8')
    pd.DataFrame(curves, columns=('time','equity')).to_csv(output/'equity.csv', index=False)
    pd.DataFrame(fills).to_csv(output/'fills.csv', index=False)
    print(output.name, result['net_return'], result['annualized'], result['max_drawdown'], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument('--opening-range', action='store_true')
    variants.add_argument('--concentrated-trend', action='store_true')
    variants.add_argument('--incumbent-persistence', action='store_true')
    variants.add_argument('--domestic-regime', action='store_true')
    args = parser.parse_args()
    dataset = sources(include_high=args.opening_range or args.concentrated_trend
                      or args.incumbent_persistence or args.domestic_regime)
    sessions = dataset[2]
    if args.domestic_regime:
        for name, route, slip, fees in [('control', False, .001, 1), ('route', True, .001, 1),
                                       ('route_stress', True, .003, 2)]:
            simulate(dataset, sessions, False, slip, fees, args.output / name, True, incumbent=True,
                     domestic_routing=route)
        for name, dates in [('first', sessions[:121]), ('second', sessions[121:])]:
            simulate(dataset, dates, False, .001, 1, args.output / name, True, incumbent=True,
                     domestic_routing=True)
        return
    if args.incumbent_persistence:
        for name, keep, slip, fees in [('control', False, .001, 1), ('persist', True, .001, 1),
                                      ('persist_stress', True, .003, 2)]:
            simulate(dataset, sessions, False, slip, fees, args.output / name, True, incumbent=keep)
        for name, dates in [('first', sessions[:121]), ('second', sessions[121:])]:
            simulate(dataset, dates, False, .001, 1, args.output / name, True, incumbent=True)
        return
    if args.concentrated_trend:
        for name, sleeves, exit_early in [('control', 2, False), ('concentrate', 1, False),
                                          ('fast_exit', 2, True), ('combined', 1, True)]:
            simulate(dataset, sessions, False, .001, 1, args.output / name, True, sleeves, exit_early)
        simulate(dataset, sessions, False, .003, 2, args.output / 'combined_stress', True, 1, True)
        for name, dates in [('first', sessions[:121]), ('second', sessions[121:])]:
            simulate(dataset, dates, False, .001, 1, args.output / name, True, 1, True)
        return
    if args.opening_range:
        for name, slip, fees, enabled in [('control', .001, 1, False), ('opening', .001, 1, True),
                                         ('opening_stress', .003, 2, True)]:
            simulate(dataset, sessions, False, slip, fees, args.output / name, enabled)
        for name, dates in [('first', sessions[:121]), ('second', sessions[121:])]:
            simulate(dataset, dates, False, .001, 1, args.output / name, True)
        return
    for name, confirm, slip, fees in [('control', False, .001, 1), ('peer', True, .001, 1),
                                      ('peer_stress', True, .003, 2)]:
        simulate(dataset, sessions, confirm, slip, fees, args.output / name)
    for part, dates in [('first', sessions[:121]), ('second', sessions[121:])]:
        simulate(dataset, dates, True, .001, 1, args.output / part)


if __name__ == '__main__':
    main()
