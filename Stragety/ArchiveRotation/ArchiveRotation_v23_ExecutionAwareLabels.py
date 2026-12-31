"""Offline comparison of matched-price versus marked-cash training labels.

Install once in the isolated research environment:
    python -m venv --system-site-packages output/analysis/archive_rotation/ml_env
    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m pip install scikit-learn==1.7.2
Preliminary check (not a live command or an after-tax performance proof):
    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.ArchiveRotation_v23_ExecutionAwareLabels --cache output/analysis/archive_rotation/minute_cache --supplement output/analysis/archive_rotation/supplemented_completed_view_2020 --daily-reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/v23 --split train

Non-ST, price >=CNY 3, 20-session median turnover >=CNY 5m, positive float
size and 60 complete sessions; rank inside the lowest-turnover 30%.
Compare turnover control and the same fixed 80-tree model trained with
matched-price proxy labels or cash/inventory labels on CNY 100000/12 slots.
New labels keep no-fill cash and unsold shares marked at the 20-session
endpoint, with actual capacity, lots, fees and 10bp slippage. Unknown held
minutes and reference-change intervals stay unresolved. No cash/stock
corporate-action or tax settlement is inferred from those price changes.
Refit every 60 sessions, at most 384 mature signal dates, minimum 120 dates.
Hold 12 names; review every five sessions, retain rank 36, refill/trim daily.
Next-session 09:32 sells/09:33 buys obey T+1, fees and minute capacity.
Corporate actions/taxes remain unsettled in this preliminary account.
See StrategicResearchDirectionsAndEffectivenessRecords.md for gates and limits.
"""

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.audit_reference_changes import reference_bridge
from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.execution_labels import marked_labels
from Stragety.ArchiveRotation.online_boosting import causal_tree_scores
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


HOLD = 20
RULES = tuple(Rule(name, style, 12, 5, 0, retention_rank=36, replenish=True,
                   trim_excess_fraction=0.) for name, style in (
                       ('label_control', 'control'), ('label_proxy_tree', 'proxy'), ('label_marked_tree', 'marked')))


def inputs(panel):
    validate_days(panel.day)
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'high', 'low', 'risk_warning', 'turnover_proxy', 'float_value_proxy',
            'execution_preclose', 'bridge', 'open_932', 'open_933', 'volume_931', 'volume_932')
    data = {name: active.pivot(index='day', columns='code', values=name) for name in keys}
    close = data['close']
    returns = (close / data['execution_preclose'] - 1).clip(-.1, .1)
    logs = np.log1p(returns)
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (close.rolling(60).count().ge(60) & close.ge(3) & data['risk_warning'].eq(0)
                & turnover.ge(50_000) & size.gt(0))
    turnover_rank = turnover.where(eligible).rank(axis=1, pct=True)
    pool = eligible & turnover_rank.le(.30)
    factors = dict(r5=logs.rolling(5).sum(), r20=logs.rolling(20).sum(),
                   r60=logs.rolling(60).sum(), vol20=returns.rolling(20).std(),
                   range5=((data['high'] - data['low']) / close).rolling(5).mean(),
                   turnover=turnover, size=size, turnover_ratio=data['turnover_proxy'] / turnover,
                   price=close)
    x = np.stack([(factor.where(pool).rank(axis=1, pct=True) - .5).to_numpy(dtype=np.float32)
                  for factor in factors.values()], axis=-1)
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
    return x, valid, target, tuple(factors), turnover_rank.where(pool)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--split', choices=('train', 'validation'), default='train')
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES), nargs='+')
    args = parser.parse_args()
    if args.split == 'validation' and not args.rule:
        parser.error('validation requires explicit frozen --rule choices')
    years = range(MIN_YEAR, 2023 if args.split == 'train' else 2024)
    reference = reference_bridge(read_reference(args.daily_reference, years))
    panel = load_panel(args.cache, years, args.supplement)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']]
                    .itertuples(index=False, name=None))
    x, valid, target, names, turnover_rank = inputs(panel)
    dates = turnover_rank.index.to_numpy()
    args.output.mkdir(parents=True, exist_ok=True)
    selection = pd.DataFrame(valid, index=turnover_rank.index, columns=turnover_rank.columns)
    cash_labels, label_audit = marked_labels(panel, reference, selection, holding=HOLD)
    observed = int((valid & np.isfinite(target))[:-HOLD - 1].sum())
    label_audit['proxy_mature_matched_labels'] = observed
    (args.output / f'{args.split}_label_audit.json').write_text(json.dumps(label_audit, indent=2), encoding='utf-8')
    if label_audit['finite_labels'] <= observed:
        raise ValueError('new labels do not improve mature decision coverage')
    cash_labels = pd.DataFrame(cash_labels, index=selection.index, columns=selection.columns).clip(-.30, .30)
    cash_target = cash_labels.sub(cash_labels.mean(axis=1), axis=0).to_numpy(dtype=np.float32)
    proxy, proxy_fits = causal_tree_scores(x, valid, target, dates, label_hold=HOLD)
    marked, marked_fits = causal_tree_scores(x, valid, cash_target, dates, label_hold=HOLD)
    scores = {'control': -turnover_rank}
    for name, values in (('proxy', proxy), ('marked', marked)):
        prediction = pd.DataFrame(values, index=turnover_rank.index, columns=turnover_rank.columns)
        ranks = prediction.rank(axis=1, pct=True, ascending=False)
        scores[name] = -ranks.where(prediction.notna().any(axis=1), turnover_rank, axis=0)
    days = pd.Index(sorted(panel.day.unique()))
    scores = {name: score.reindex(days) for name, score in scores.items()}
    args.output.mkdir(parents=True, exist_ok=True)
    for name, fits in (('proxy', proxy_fits), ('marked', marked_fits)):
        for fit in fits:
            fit['last_label_maturity'] = fit.pop('last_label_sale')
        if not all(fit['last_label_maturity'] <= fit['day'] for fit in fits):
            raise ValueError('unmatured training label')
        (args.output / f'{args.split}_{name}_fits.json').write_text(json.dumps(fits, indent=2), encoding='utf-8')
    audit = dict(feature_names=names, fit_interval=60, label_holding_sessions=HOLD,
                 valid_stock_dates=int(valid.sum()),
                 matched_label_stock_dates=int((valid & np.isfinite(target)).sum()),
                 mature_signal_stock_dates=int(valid[:-HOLD - 1].sum()),
                 mature_matched_label_stock_dates=int((valid & np.isfinite(target))[:-HOLD - 1].sum()),
                 execution_label_audit=label_audit, proxy_fits=len(proxy_fits), marked_fits=len(marked_fits),
                 all_fits_use_mature_labels=True, labels_are_settled_cash_returns=False,
                 versions={name: version(name) for name in ('scikit-learn', 'numpy', 'scipy', 'pandas')},
                 source_sha256={str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                                for path in (Path(__file__), Path(__file__).with_name('online_boosting.py'),
                                             Path(__file__).with_name('execution_labels.py'))})
    (args.output / f'{args.split}_model_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    split = {args.split: (20200101, 20221231) if args.split == 'train' else (20230101, 20231231)}
    rules = [rule for rule in RULES if args.rule is None or rule.name in args.rule]
    run_splits(panel, scores, pd.Series(1., index=days), rules, split, 100_000,
               args.output, args.split, suspended)
    path = args.output / f'{args.split}.json'
    results = json.loads(path.read_text(encoding='utf-8'))
    for result in results:
        result.update(return_basis='preliminary_raw_price_corporate_actions_and_taxes_unsettled',
                      taxes_settled=False, after_tax_performance_verified=False)
    path.write_text(json.dumps(results, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
