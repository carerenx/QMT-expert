"""Offline fixed20-session first-repurchase event screen, not portfolio CAGR.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.diagnose_first_repurchase --root output/analysis/archive_rotation --output output/analysis/archive_rotation/first_repurchase_train.json
Gross cash-rights check (always use a fresh output):
    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.diagnose_first_repurchase --root output/analysis/archive_rotation --cash-events output/analysis/archive_rotation/repurchase_rights_candidates_reviewed.json --cash-notices output/analysis/archive_rotation/repurchase_rights_notices_2020_2022 --output output/analysis/archive_rotation/first_repurchase_cash_rights_train.json

Only2020-2022 market data,2021-2022 first observed issuer/year title groups.
Require original-verified executed cash/shares/date, no same-day ambiguity,
unknown/revised first groups or superseding known group before entry. Observe
one full session strictly after publication date, enter following09:33;
attempt sale20 sessions later09:32. Non-ST,60 complete closes,price>=5,
median20 turnover>=CNY10m. Compare same-date eligible market. CNY100000/12
per independent event, actual lots/capacity/T+1/fees,10bp slippage; cash/no-fill
and unsold inventory retained. Unknown held minutes/reference changes stay
unresolved unless explicit verified cash-only sources are supplied. These
cash labels include scheduled gross rights and receivables, no reinvestment
or dividend-tax settlement. Date buckets are not observed release times. Dedicated-title
scope, full disclosure history and taxes unverified. Fixed20-day moving-block
2000-resample uncertainty is diagnostic only. See the research record.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import load_panel
from Stragety.ArchiveRotation.execution_labels import marked_labels
from Stragety.ArchiveRotation.forecast_timeline import disclosure_groups, latest_ready_group
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def selections(panel, groups, records):
    validate_days(panel.day)
    days = pd.Index(sorted(panel.day.unique()), name='day')
    active = panel.loc[panel.trading.eq(1)]
    close = active.pivot(index='day', columns='code', values='close').reindex(days)
    risk = active.pivot(index='day', columns='code', values='risk_warning').reindex_like(close)
    volume = active.pivot(index='day', columns='code', values='turnover_proxy').reindex_like(close)
    eligible = close.rolling(60).count().eq(60) & close.ge(5) & risk.eq(0) & volume.rolling(20).median().ge(100_000)
    signal = pd.DataFrame(False, index=days, columns=close.columns)
    lookup = {row['source_file']: row for row in records}
    seen = set()
    counts = Counter()
    decisions = []
    for group in sorted(groups, key=lambda row: (row['publication_day'], row['code'])):
        code = group['code']
        key = (code, group['publication_day'] // 10000)
        if key in seen:
            continue
        seen.add(key)
        counts['first_observed_issuer_year_groups'] += 1
        decision = group['decision_day']
        ready = group['ready_day']
        market_code = ('sh' if code.startswith('6') else 'sz') + code
        if group['same_day_ambiguous'] or group['revision_or_supplement']:
            reason = 'ambiguous_or_revision_first_group'
        elif decision not in days or ready is None or ready > 20221231:
            reason = 'outside_entry_calendar'
        elif latest_ready_group(groups, code, ready) != group:
            reason = 'superseded_before_entry'
        elif not lookup[group['source_files'][0]]['source_verified']:
            reason = 'first_execution_terms_unresolved'
        elif market_code not in eligible or not eligible.at[decision, market_code]:
            reason = 'market_eligibility_failed'
        else:
            reason = 'selected'
            signal.at[decision, market_code] = True
        counts[reason] += 1
        decisions.append(dict(code=code, publication_day=group['publication_day'],
                              decision_day=decision, entry_day=ready, source_files=group['source_files'], reason=reason))
    control = eligible.where(signal.any(axis=1), False, axis=0)
    return dict(repurchase_first=signal, market_control=control), dict(counts), decisions


def summarize(labels, mask, counts, holding=20):
    frame = pd.DataFrame(labels, index=mask.index, columns=mask.columns)
    daily = frame.mean(axis=1).dropna()
    mature = mask.iloc[:max(0, len(mask) - holding - 1)]
    return dict(selected_events=int(mask.to_numpy().sum()), signal_days=len(daily), outcomes=counts,
                immature_decisions=int(mask.to_numpy().sum()) - counts['mature_decisions'],
                mature_events_by_signal_year={str(year): int(part.to_numpy().sum())
                    for year, part in mature.groupby(mature.index // 10000)},
                finite_fraction=counts['finite_labels'] / counts['mature_decisions'] if counts['mature_decisions'] else 0.,
                daily_equal_weight_mean=float(daily.mean()) if len(daily) else None,
                yearly_daily_means={str(year): float(part.mean()) for year, part in daily.groupby(daily.index // 10000)},
                daily_means={str(day): float(value) for day, value in daily.items()})


def block_interval(paired, calendar):
    if len(calendar) < 20 or not paired:
        return None
    values = pd.Series(paired, dtype=float)
    values.index = values.index.astype(int)
    values = values.reindex(calendar).to_numpy()
    rng = np.random.default_rng(20261204)
    means = []
    blocks = int(np.ceil(len(values) / 20))
    for _ in range(2000):
        starts = rng.integers(0, len(values) - 20 + 1, size=blocks)
        sample = np.concatenate([values[start:start + 20] for start in starts])[:len(values)]
        if np.isfinite(sample).any():
            means.append(float(np.nanmean(sample)))
    return dict(block_sessions=20, draws=2000, finite_draws=len(means), seed=20261204,
                percentile95=[float(value) for value in np.percentile(means, [2.5, 97.5])],
                scope='overlapping event-date means, not independent-stock or universal-performance proof')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cash-events', type=Path)
    parser.add_argument('--cash-notices', type=Path, nargs='+')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior outputs')
    if (args.cash_events is None) != (args.cash_notices is None):
        parser.error('cash events and original notices must be supplied together')
    root = args.root
    inspection_path = root / 'first_repurchase_inspection_cashlabels.json'
    manifest_path = root / 'first_repurchase_2021_2022/collection_manifest.json'
    inspection = json.loads(inspection_path.read_text(encoding='utf-8'))
    for path, digest in inspection['source_sha256'].items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError('upstream source changed: ' + path)
    if not inspection['summary']['requested_source_integrity_checks_passed']:
        raise ValueError('requested source integrity checks failed')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    cache = root / 'supplemented_completed_view_2020'
    reference_path = root / 'daily_reference'
    years = (2020, 2021, 2022)
    panel = load_panel(cache, years)
    reference = read_reference(reference_path, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    cash_events = load_distributions(args.cash_events, args.cash_notices, reference) if args.cash_events else None
    days = sorted(panel.day.unique())
    groups = disclosure_groups(manifest['notices'], days)
    masks, selection_counts, decisions = selections(panel, groups, inspection['records'])
    reports = {}
    for name, mask in masks.items():
        labels, counts = marked_labels(panel, reference, mask, holding=20, cash_distributions=cash_events)
        reports[name] = summarize(labels, mask, counts)
        brief = {key: value for key, value in reports[name].items() if key != 'daily_means'}
        brief['outcomes'] = {key: value for key, value in counts.items() if key != 'cash_rights_labels'}
        print(name, json.dumps(brief), flush=True)
    signal = reports['repurchase_first']
    control = reports['market_control']
    paired = {day: value - control['daily_means'][day] for day, value in signal['daily_means'].items()
              if day in control['daily_means']}
    difference = float(np.mean(list(paired.values()))) if paired else None
    passed = (signal['signal_days'] >= 100
              and all(signal['mature_events_by_signal_year'].get(str(year), 0) >= 30 for year in (2021, 2022))
              and min(signal['finite_fraction'], control['finite_fraction']) >= .95
              and signal['daily_equal_weight_mean'] is not None and signal['daily_equal_weight_mean'] > 0
              and all(signal['yearly_daily_means'].get(str(year), -1) > 0 for year in (2021, 2022))
              and difference is not None and difference > 0)
    sources = [Path(__file__), inspection_path, manifest_path, cache / 'view_manifest.json',
               Path(__file__).with_name('execution.py'), Path(__file__).with_name('execution_labels.py'),
               Path(__file__).with_name('forecast_timeline.py')]
    sources += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in years]
    if args.cash_events:
        sources += [args.cash_events, Path(__file__).with_name('distribution_book.py'),
                    Path(__file__).with_name('verify_distribution_notices.py')]
    result = dict(start=20200101, end=20221231, event_publication_years=[2021, 2022], holding_sessions=20,
                  reports=reports, selection_counts=selection_counts, selection_decisions=decisions,
                  paired_signal_minus_control_daily_mean=difference,
                  paired_moving_block_interval=block_interval(paired, [day for day in days if day >= 20210101]),
                  screen_passed=passed, portfolio_backtest=False, first_ever_disclosures_verified=False,
                  after_tax_performance_verified=False, all_intervening_updates_verified=False,
                  cash_rights_basis='scheduled_gross_cash_no_reinvestment' if args.cash_events else 'unsettled',
                  source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
