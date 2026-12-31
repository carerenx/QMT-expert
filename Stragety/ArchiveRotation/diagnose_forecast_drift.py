"""Conditional 2021Q1 forecast event screen, not an annualized portfolio.

    python -m Stragety.ArchiveRotation.diagnose_forecast_drift --root output/analysis/archive_rotation --output output/analysis/archive_rotation/forecast_drift_q1.json

Only 2020+ inputs. First observed issuer/date group, one event per issuer;
wait one complete session after publication, enter following 09:33. Positive
prior/current attributable profit and arithmetically checked growth: >=100%
versus 0..100%. Non-ST, 60 closes, price>=5, median20 turnover>=CNY10m.
Fixed five-session exit at 09:32, CNY100000/12 budget per independent event,
10bp slippage, actual lots, volume caps and fees. No live command.
Same-day ambiguity/unknown/superseding updates block new entries. Updates
after entry do not change this fixed-horizon diagnostic. This assumes the
retrieved date/version scope; entire issuer history/release time and final
cash/stock distribution taxes are NOT established. See research record.
"""

import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.execution import load_panel
from Stragety.ArchiveRotation.execution_labels import marked_labels
from Stragety.ArchiveRotation.forecast_timeline import latest_ready_group
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def growth_bucket(record):
    if (record['fiscal_period'] != '2021Q1' or record['comparison_period'] != '2020Q1'
            or not all(record['checks'].values()) or not record['table_positive_base_growth_verified']
            or record['distinct_table_terms'] != 1 or record['is_revision']):
        return None
    terms = record['table_terms'][0]['terms']
    if (terms['profit_state'] != 'positive_profit' or Decimal(terms['previous_profit_yuan']) <= 0
            or not terms['positive_base_growth_verified']):
        return None
    growth = Decimal(terms['literal_growth_low_pct'])
    return 'high_growth' if growth >= 100 else 'ordinary_growth' if growth >= 0 else None


def selections(panel, groups, records):
    validate_days(panel.day)
    days = pd.Index(sorted(panel.day.unique()), name='day')
    active = panel.loc[panel.trading.eq(1)]
    close = active.pivot(index='day', columns='code', values='close').reindex(days)
    turnover = active.pivot(index='day', columns='code', values='turnover_proxy').reindex_like(close)
    risk = active.pivot(index='day', columns='code', values='risk_warning').reindex_like(close)
    eligible = close.rolling(60).count().eq(60) & close.ge(5) & risk.eq(0) & turnover.rolling(20).median().ge(100_000)
    masks = {name: pd.DataFrame(False, index=days, columns=close.columns)
             for name in ('high_growth', 'ordinary_growth')}
    lookup = {record['source_file']: record for record in records}
    seen = set()
    counts = Counter()
    decisions = []
    for group in sorted(groups, key=lambda row: (row['publication_day'], row['code'])):
        code = group['code']
        if code in seen:
            continue
        seen.add(code)
        counts['first_observed_issuer_groups'] += 1
        reason = None
        bucket = None
        ready = group['ready_day']
        decision = group['decision_day']
        market_code = ('sh' if code.startswith('6') else 'sz') + code
        if group['same_day_ambiguous'] or group['revision_or_supplement']:
            reason = 'ambiguous_or_revision_first_group'
        elif ready is None or decision not in days or ready > 20210430:
            reason = 'outside_fixed_entry_window'
        elif latest_ready_group(groups, code, ready) != group:
            reason = 'superseded_before_entry'
        else:
            bucket = growth_bucket(lookup[group['source_files'][0]])
            if bucket is None:
                reason = 'financial_terms_unresolved_or_outside_positive_growth'
            elif market_code not in eligible or not eligible.at[decision, market_code]:
                reason = 'market_eligibility_failed'
        if reason is None:
            masks[bucket].at[decision, market_code] = True
            reason = bucket
        counts[reason] += 1
        decisions.append(dict(code=code, decision_day=decision, entry_day=ready,
                              source_files=group['source_files'], reason=reason))
    return masks, dict(counts), decisions


def summarize(labels, mask, counts):
    frame = pd.DataFrame(labels, index=mask.index, columns=mask.columns)
    daily = frame.mean(axis=1).dropna()
    finite = labels[np.isfinite(labels)]
    event_rows = []
    for row, column in zip(*np.nonzero(mask.to_numpy())):
        value = labels[row, column]
        event_rows.append(dict(decision_day=int(mask.index[row]), code=str(mask.columns[column]),
                               return_on_budget=float(value) if np.isfinite(value) else None))
    return dict(selected_events=int(mask.to_numpy().sum()), signal_days=len(daily), outcomes=counts,
                finite_fraction=counts['finite_labels'] / counts['mature_decisions'] if counts['mature_decisions'] else 0,
                daily_equal_weight_mean=float(daily.mean()) if len(daily) else None,
                event_mean=float(finite.mean()) if len(finite) else None,
                event_median=float(np.median(finite)) if len(finite) else None,
                positive_event_fraction=float((finite > 0).mean()) if len(finite) else None,
                daily_means={str(day): float(value) for day, value in daily.items()}, events=event_rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root
    inspection_path = root / 'earnings_forecast_q1_chain_financial_inspection.json'
    timing_path = root / 'earnings_forecast_q1_chain_audit_v2.json'
    inspection = json.loads(inspection_path.read_text(encoding='utf-8'))
    timing = json.loads(timing_path.read_text(encoding='utf-8'))
    for report in (inspection, timing):
        for path, digest in report['source_sha256'].items():
            if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
                raise ValueError('upstream source changed: ' + path)
    if not timing['summary']['requested_scope_checks_passed']:
        raise ValueError('requested date/version retrieval audit failed')
    cache = root / 'supplemented_completed_view_2020'
    panel = load_panel(cache, (2020, 2021))
    panel = panel.loc[panel.day.le(20210531)]
    reference = read_reference(root / 'daily_reference', (2020, 2021))
    reference = reference.loc[reference.day.le(20210531)]
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    masks, counts, decisions = selections(panel, timing['groups'], inspection['records'])
    reports = {}
    for name, mask in masks.items():
        labels, outcomes = marked_labels(panel, reference, mask, holding=5)
        reports[name] = summarize(labels, mask, outcomes)
        print(name, json.dumps({key: value for key, value in reports[name].items()
                               if key not in ('daily_means', 'events')}), flush=True)
    high = reports['high_growth']
    ordinary = reports['ordinary_growth']
    passed = (min(high['selected_events'], ordinary['selected_events']) >= 30
              and min(high['finite_fraction'], ordinary['finite_fraction']) >= .95
              and high['daily_equal_weight_mean'] > 0
              and high['daily_equal_weight_mean'] > ordinary['daily_equal_weight_mean'])
    paths = [Path(__file__), inspection_path, timing_path, cache / 'view_manifest.json',
             Path(__file__).with_name('execution_labels.py'), Path(__file__).with_name('execution.py')]
    paths += [directory / f'{year}.parquet' for directory in (cache, root / 'daily_reference')
              for year in (2020, 2021)]
    result = dict(conditional_date_availability_diagnostic=True, first_ever_disclosures_verified=False,
                  entry_window_end=20210430, panel_end=20210531, holding_sessions=5,
                  selection_counts=counts, reports=reports, screen_passed=passed,
                  portfolio_backtest=False, after_tax_performance_verified=False,
                  selection_decisions=decisions,
                  source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
