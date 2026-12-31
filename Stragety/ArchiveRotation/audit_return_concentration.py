"""Reconcile stock profit contributions for a frozen raw-price account replay."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days


def reconcile(nav, trades, closes, initial):
    validate_days(nav.day)
    if len(trades):
        validate_days(trades.day)
    quantity = trades.groupby('code').signed_shares.sum()
    cash_flow = (-trades.signed_shares * trades.price - trades.fee).groupby(trades.code).sum()
    active = quantity.loc[quantity.ne(0)]
    if active.lt(0).any() or not set(active.index) <= closes.keys():
        raise ValueError('invalid terminal inventory or absent mark')
    terminal_value = quantity.mul(pd.Series(closes)).fillna(0)
    pnl = cash_flow.add(terminal_value, fill_value=0).sort_values(ascending=False)
    terminal = float(nav.equity.iloc[-1])
    if not np.isclose(pnl.sum(), terminal - initial, rtol=0, atol=.005):
        raise ValueError('stock contributions do not reconcile to terminal equity')
    if not np.isclose(initial + cash_flow.sum(), nav.cash.iloc[-1], rtol=0, atol=.005):
        raise ValueError('trade cash flows do not reconcile to terminal cash')
    equity = pd.Series(np.r_[initial, nav.equity.to_numpy()])
    returns = equity.pct_change().iloc[1:].set_axis(nav.day)
    yearly = {str(int(year)): float((1 + data).prod() - 1)
              for year, data in returns.groupby(returns.index // 10000)}
    winners = pnl.loc[pnl.gt(0)]
    return dict(net_profit=float(pnl.sum()), stocks=len(pnl), winners=len(winners),
                positive_contribution=float(winners.sum()),
                top3_profit=float(pnl.head(3).sum()),
                top3_share_of_positive=float(winners.head(3).sum() / winners.sum()) if len(winners) else None,
                yearly_net_returns=yearly,
                stock_contributions={code: float(value) for code, value in pnl.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--result-dir', type=Path, required=True)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--rule', required=True)
    parser.add_argument('--stage', choices=('development', 'holdout', 'assessment', 'continuous'),
                        default='development')
    args = parser.parse_args()
    rows = json.loads((args.result_dir / f'{args.stage}.json').read_text(encoding='utf-8'))
    output = []
    for row in rows:
        if row['rule'] != args.rule or row['strict_limits']:
            continue
        stem = f'{row["split"]}_{args.rule}_standard'
        nav = pd.read_csv(args.result_dir / f'{stem}_equity.csv')
        trades = pd.read_csv(args.result_dir / f'{stem}_orders.csv')
        validate_days(nav.day)
        codes = sorted(set(trades.code))
        marks = {}
        for year in sorted(set(nav.day // 10000)):
            cache = args.cache
            if args.supplement and (args.supplement / f'{year}.json').exists():
                cache = args.supplement
            data = pd.read_parquet(cache / f'{year}.parquet', columns=['day', 'code', 'close'],
                                   filters=[('code', 'in', codes)])
            data = data.loc[data.day.le(nav.day.iloc[-1])]
            marks.update(data.sort_values('day').groupby('code').close.last().to_dict())
        attribution = reconcile(nav, trades, marks, 100_000.)
        attribution.update(split=row['split'], rule=row['rule'])
        output.append(attribution)
        print(row['split'], 'yearly', attribution['yearly_net_returns'],
              'top3 share of positive', attribution['top3_share_of_positive'], flush=True)
    (args.result_dir / f'{args.rule}_contribution.json').write_text(
        json.dumps(output, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
