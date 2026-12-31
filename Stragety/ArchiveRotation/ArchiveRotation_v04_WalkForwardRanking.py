"""Train a causal stock ranker from trailing executable ten-session excess returns.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v04_WalkForwardRanking --cache output/analysis/archive_rotation/minute_cache --output output/analysis/archive_rotation/v04

Positions use the common T+1 cash ledger. The ranker refits every 20 sessions
using only labels whose simulated sale is already observable. See the
research record for sample split, features and diagnostics.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.diagnose_candidates import audited_open
from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.online_ranking import causal_scores as fit_causal_scores


LABEL_HOLD = 10
FIT_INTERVAL = 20
FIT_HISTORY = 384
MIN_TRAIN_DAYS = 120
RULES = (
    Rule('walkforward_10', 'learned', 12, 10, 0.0),
    Rule('walkforward_10_breadth', 'learned', 12, 10, .40),
    Rule('walkforward_10_concentrated', 'learned', 5, 10, .40),
)


def inputs(panel):
    validate_days(panel.day)
    wide = {}
    for col in ('close', 'high', 'low', 'turnover_proxy', 'open_932', 'open_933',
                'volume_931', 'volume_932'):
        wide[col] = panel.pivot(index='day', columns='code', values=col)
    close = wide['close']
    yesterday = close.shift()
    ret = (close / yesterday - 1).clip(-.10, .10)
    daily = np.log1p(ret)
    momentum = daily.rolling(60).sum()
    value = wide['turnover_proxy']
    median_value = value.rolling(20).median()
    eligible = (close >= 5) & momentum.notna() & (median_value >= 100_000)
    breadth = (momentum > 0).where(eligible).mean(axis=1)
    high = wide['high']
    low = wide['low']
    raw = {
        'r1': ret, 'r5': daily.rolling(5).sum(), 'r20': daily.rolling(20).sum(),
        'r60': momentum, 'vol20': ret.rolling(20).std(),
        'range5': ((high - low) / close).rolling(5).mean(),
        'turnover': median_value, 'turnover_ratio': value / median_value,
        'close_location': (close - low) / (high - low).replace(0, np.nan),
        'opening_reversion': close / wide['open_932'] - 1,
    }
    ranked = [(x.where(eligible).rank(axis=1, pct=True) - .5).to_numpy(dtype=np.float32)
              for x in raw.values()]
    scores = np.stack(ranked, axis=-1)
    valid_prediction = eligible.to_numpy() & (np.isfinite(scores).sum(axis=-1) >= len(raw) - 1)
    scores = np.nan_to_num(scores, nan=0)
    entry = audited_open(wide['open_933'], wide['volume_932'], yesterday).shift(-1)
    exit_price = audited_open(wide['open_932'], wide['volume_931'], yesterday).shift(-1 - LABEL_HOLD)
    target = ((exit_price / entry - 1).clip(-.20, .20)).where(eligible)
    excess = target.sub(target.mean(axis=1), axis=0).to_numpy(dtype=np.float32)
    return close, scores, valid_prediction, excess, breadth, tuple(raw)


def causal_scores(features, valid_prediction, targets, dates, names):
    return fit_causal_scores(features, valid_prediction, targets, dates, names,
                             label_hold=LABEL_HOLD, fit_interval=FIT_INTERVAL,
                             fit_history=FIT_HISTORY, min_train_days=MIN_TRAIN_DAYS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    splits = {
        'train': (20200101, 20221231), 'validation': (20230101, 20231231),
    }
    panel = load_panel(args.cache, years, args.supplement)
    close, x, valid, targets, breadth, names = inputs(panel)
    dates = close.index.to_numpy()
    prediction, coefficients = causal_scores(x, valid, targets, dates, names)
    scores = pd.DataFrame(prediction, index=close.index, columns=close.columns)
    panel = panel.join(close.shift(1).stack().rename('prior_market_close'), on=['day', 'code'])
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    stage = 'development'
    run_splits(panel, {'learned': scores}, breadth, RULES, splits, 100_000, args.output, stage)
    (args.output / f'{stage}_weights.json').write_text(json.dumps(coefficients, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
