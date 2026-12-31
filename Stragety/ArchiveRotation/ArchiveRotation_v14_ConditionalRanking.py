"""Train a stock ranker inside the low-turnover universe with mature labels.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v14_ConditionalRanking --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v14

Use 12 positions, rank-36 retention, five-session checks and daily refill.
The eligible pool has prices >= CNY 3, turnover >= CNY 5 million, 60 complete
sessions, non-ST status and turnover in the lowest 30% of eligible stocks.
Refit every 20 sessions on up to 384 sessions of mature 20-session
reference-bridged excess-return labels. Compare pure turnover ranking,
learned ranking and a 50/50 rank blend. See the research record.
The --interactions research control adds pairwise products of the same
ranked features, scaled by three. --stage continuous carries one account
through 2020-2025, an already-viewed research interval.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.audit_reference_changes import reference_bridge
from Stragety.ArchiveRotation.date_scope import MIN_YEAR
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.online_ranking import causal_scores
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


HOLD = 20
RULES = tuple(Rule(name, style, 12, 5, 0, retention_rank=36, replenish=True)
              for name, style in [('conditional_control', 'control'),
                                  ('conditional_ridge', 'ridge'), ('conditional_blend', 'blend')])


def make_inputs(panel):
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'high', 'low', 'risk_warning', 'turnover_proxy', 'float_value_proxy',
            'execution_preclose', 'bridge', 'open_932', 'open_933', 'volume_931', 'volume_932')
    data = {name: active.pivot(index='day', columns='code', values=name) for name in keys}
    close = data['close']
    returns = (close / data['execution_preclose'] - 1).clip(-.1, .1)
    logs = np.log1p(returns)
    value = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    allowed = (close.rolling(60).count().ge(60) & close.ge(3) & data['risk_warning'].eq(0)
               & value.ge(50_000) & size.gt(0))
    turnover_rank = value.where(allowed).rank(axis=1, pct=True)
    pool = allowed & turnover_rank.le(.30)
    features = {
        'r5': logs.rolling(5).sum(), 'r20': logs.rolling(20).sum(),
        'r60': logs.rolling(60).sum(), 'vol20': returns.rolling(20).std(),
        'range5': ((data['high'] - data['low']) / close).rolling(5).mean(),
        'turnover': value, 'size': size, 'turnover_ratio': data['turnover_proxy'] / value,
        'price': close,
    }
    ranked = [(factor.where(pool).rank(axis=1, pct=True) - .5).to_numpy(dtype=np.float32)
              for factor in features.values()]
    x = np.stack(ranked, axis=-1)
    valid = pool.to_numpy() & np.isfinite(x).all(axis=-1)
    x = np.nan_to_num(x, nan=0)
    reference = data['execution_preclose']
    buy = data['open_933'].where(data['volume_932'].ge(50)
                                & (data['open_933'] / reference - 1).abs().lt(.048)).shift(-1)
    sale = data['open_932'].where(data['volume_931'].ge(50)
                                 & (data['open_932'] / reference - 1).abs().lt(.048)).shift(-1 - HOLD)
    bridge = data['bridge'].shift(-1 - HOLD) / data['bridge'].shift(-1)
    label = (sale / buy * bridge - 1).clip(-.30, .30).where(pool)
    target = label.sub(label.mean(axis=1), axis=0).to_numpy(dtype=np.float32)
    return x, valid, target, tuple(features), turnover_rank.where(pool)


def expand_interactions(features, names):
    arrays = [features]
    expanded_names = list(names)
    for first in range(features.shape[-1]):
        for second in range(first, features.shape[-1]):
            product = features[:, :, first] * features[:, :, second]
            arrays.append((product * 3.)[:, :, None])
            expanded_names.append(f'{names[first]}*{names[second]}')
    return np.concatenate(arrays, axis=-1), tuple(expanded_names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=('development', 'continuous'), default='development')
    parser.add_argument('--interactions', action='store_true')
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024 if args.stage == 'development' else 2026)
    reference = reference_bridge(read_reference(args.daily_reference, years))
    panel = load_panel(args.cache, years, args.supplement)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    x, valid, targets, names, turnover_rank = make_inputs(panel)
    if args.interactions:
        x, names = expand_interactions(x, names)
    values, coefficients = causal_scores(x, valid, targets, turnover_rank.index.to_numpy(), names,
                                         label_hold=HOLD)
    prediction = pd.DataFrame(values, index=turnover_rank.index, columns=turnover_rank.columns)
    learned_rank = prediction.rank(axis=1, pct=True, ascending=False)
    # Before the first mature training window, all arms use the same baseline.
    learned_rank = learned_rank.where(prediction.notna().any(axis=1), turnover_rank, axis=0)
    days = pd.Index(sorted(panel.day.unique()))
    scores = {'control': -turnover_rank, 'ridge': -learned_rank,
              'blend': -(learned_rank + turnover_rank) / 2}
    scores = {name: frame.reindex(days) for name, frame in scores.items()}
    splits = ({'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
              if args.stage == 'development' else {'continuous': (20200101, 20251231)})
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    run_splits(panel, scores, pd.Series(1., index=days), RULES, splits, 100_000,
               args.output, args.stage, suspended)
    (args.output / f'{args.stage}_coefficients.json').write_text(
        json.dumps(coefficients, indent=2), encoding='utf-8')
    audit = dict(feature_count=len(names), feature_names=names, label_holding_sessions=HOLD,
                 interactions=args.interactions, fit_count=len(coefficients),
                 first_fit_day=coefficients[0]['day'] if coefficients else None,
                 last_fit_day=coefficients[-1]['day'] if coefficients else None,
                 valid_stock_dates=int(valid.sum()),
                 matched_label_stock_dates=int((valid & np.isfinite(targets)).sum()),
                 all_fits_use_mature_labels=all(row['last_label_sale'] <= row['day']
                                               for row in coefficients),
                 target_is_settled_cash_return=False)
    (args.output / f'{args.stage}_model_audit.json').write_text(
        json.dumps(audit, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
