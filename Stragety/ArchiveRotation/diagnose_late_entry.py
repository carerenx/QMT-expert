"""Compare executable afternoon entries with next-session exits under T+1."""

import argparse
import json
from pathlib import Path

import numpy as np
from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.diagnose_candidates import audited_open
from Stragety.ArchiveRotation.execution import load_panel


SIGNALS = ('afternoon_reversal', 'liquid_late_breakout', 'losers_hold_low',
           'afternoon_selloff', 'late_pressure_repair', 'liquid_drift')


def run(cache, stage, selected):
    years = range(MIN_YEAR, 2023) if stage == 'train' else (2022, 2023)
    start = 20200101 if stage == 'train' else 20230101
    end = 20221231 if stage == 'train' else 20231231
    fields = ['day', 'code', 'close', 'open_932', 'volume_931',
              'close_1430', 'close_1454', 'open_1455', 'volume_1454', 'high_through_1454',
              'low_through_1454', 'turnover_through_1454', 'turnover_proxy']
    frame = load_panel(cache, years, fields=fields)
    data = {key: frame.pivot(index='day', columns='code', values=key) for key in fields[2:]}
    previous = data['close'].shift()
    move = data['close_1454'] / previous - 1
    early_move = data['close_1430'] / previous - 1
    late_move = data['close_1454'] / data['close_1430'] - 1
    prev_turnover = data['turnover_proxy'].shift().rolling(20).median()
    typical_turnover = data['turnover_through_1454'].shift().rolling(20).median()
    unusual = data['turnover_through_1454'] / typical_turnover >= 1.5
    liquid = (prev_turnover >= 100_000) & (previous >= 5)
    day_range = (data['high_through_1454'] - data['low_through_1454']).replace(0, np.nan)
    location = (data['close_1454'] - data['low_through_1454']) / day_range
    breadth = (move > 0).where(liquid & move.notna()).mean(axis=1)
    conditions = {
        'afternoon_reversal': liquid & (early_move < -.025) & (late_move > .01) & (location > .55),
        'liquid_late_breakout': liquid & unusual & (move > .025) & (late_move > .01) & (location > .85),
        'losers_hold_low': liquid & unusual & (move < -.025) & (location < .15),
        'afternoon_selloff': liquid & (early_move > .005) & (late_move < -.02) & (location < .35),
        'late_pressure_repair': (liquid & (early_move < -.015) & (late_move > .0075)).where(
            breadth < .25, False, axis=0),
        'liquid_drift': liquid & unusual & (move > .005) & (move < .025) & (late_move < .005),
    }
    entry = audited_open(data['open_1455'], data['volume_1454'], previous)
    exit_quote = audited_open(data['open_932'], data['volume_931'], previous)
    result = []
    for horizon in (1, 3, 5):
        outcome = (exit_quote.shift(-horizon) / entry - 1).loc[start:end].iloc[:-horizon]
        baseline = outcome.where(liquid).mean(axis=1)
        for name, condition in conditions.items():
            if selected and name != selected:
                continue
            trades = outcome.where(condition)
            average = trades.mean(axis=1).dropna()
            if not len(average):
                continue
            result.append(dict(stage=stage, signal=name, sessions=horizon, dates=len(average),
                               selections=int(condition.loc[outcome.index].sum().sum()),
                               matches=int(trades.count().sum()),
                               net_40bp=float(average.mean() - .004),
                               relative=float((average - baseline).mean()),
                               yearly_net_40bp={str(year): float(x.mean() - .004) for year, x
                                                in average.groupby(average.index // 10000)}))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('train', 'validation'), required=True)
    parser.add_argument('--signal', choices=SIGNALS)
    args = parser.parse_args()
    if args.stage == 'validation' and args.signal is None:
        parser.error('validation requires one frozen signal')
    result = run(args.cache, args.stage, args.signal)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    for row in result:
        print(row['signal'], row['sessions'], row['dates'],
              f"net={row['net_40bp']:+.3%}", f"relative={row['relative']:+.3%}")


if __name__ == '__main__':
    main()
