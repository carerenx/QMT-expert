"""Offline forecast/price-response screen; no portfolio or annualized claim.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.diagnose_forecast_reaction --root output/analysis/archive_rotation --output output/analysis/archive_rotation/forecast_reaction_q1.json

Only2020+ inputs, dedicated2021Q1 forecasts versus2020Q1, positive profits
and nonnegative arithmetically verified growth. First observed issuer group;
unknown/same-day/revised/superseded groups block entry. Publication timestamps
are date buckets, not actual times. Observe all sessions from publication
date through the first complete session strictly after it; classify stock
reference-log-return minus prior-eligible market median over this window
as nonpositive or positive. Enter following09:33; attempted exit five
sessions later09:32. CNY100000/12 per independent event, actual lots,
capacity,T+1,fees and10bp slippage; no-fill cash and unsold inventory retained.
Non-ST,price>=5,median20 turnover>=CNY10m,60 complete closes. No pre2020
warmup. Response is a conservative observation proxy, not timestamp-precise
announcement surprise. Unknown rights/held minutes unresolved; taxes and
entire disclosure history unverified. See the strategy research record.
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


def response_inputs(panel):
    validate_days(panel.day)
    days = pd.Index(sorted(panel.day.unique()), name='day')
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'execution_preclose', 'risk_warning', 'turnover_proxy')
    data = {key: active.pivot(index='day', columns='code', values=key).reindex(days) for key in keys}
    close = data['close']
    eligible = (close.rolling(60).count().eq(60) & close.ge(5) & data['risk_warning'].eq(0)
                & data['turnover_proxy'].rolling(20).median().ge(100_000))
    logs = np.log(close / data['execution_preclose'].where(data['execution_preclose'].gt(0)))
    logs = logs.where(np.isfinite(logs) & close.shift().notna())
    market = logs.where(eligible.shift(1, fill_value=False)).median(axis=1)
    return eligible, logs, market


def observed_response(logs, market, code, publication_day, decision_day):
    validate_days([publication_day, decision_day])
    if decision_day <= publication_day or code not in logs:
        return None
    window = logs.loc[(logs.index >= publication_day) & (logs.index <= decision_day), code]
    benchmark = market.reindex(window.index)
    if not len(window) or not np.isfinite(window).all() or not np.isfinite(benchmark).all():
        return None
    return float((window - benchmark).sum())


def selections(panel, groups, records):
    eligible, logs, market = response_inputs(panel)
    days = eligible.index
    names = ('all_positive_growth', 'nonpositive_response', 'positive_response')
    masks = {name: pd.DataFrame(False, index=days, columns=eligible.columns) for name in names}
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
        ready = group['ready_day']
        decision = group['decision_day']
        market_code = ('sh' if code.startswith('6') else 'sz') + code
        response = None
        bucket = None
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
            else:
                response = observed_response(logs, market, market_code, group['publication_day'], decision)
                if response is None:
                    reason = 'observation_window_unresolved'
                else:
                    reason = 'nonpositive_response' if response <= 0 else 'positive_response'
                    masks['all_positive_growth'].at[decision, market_code] = True
                    masks[reason].at[decision, market_code] = True
        counts[reason] += 1
        decisions.append(dict(code=code, decision_day=decision, entry_day=ready, growth_bucket=bucket,
                              response_log_excess=response, source_files=group['source_files'], reason=reason))
    return masks, dict(counts), decisions


def summarize(labels, mask, counts):
    daily = pd.DataFrame(labels, index=mask.index, columns=mask.columns).mean(axis=1).dropna()
    events = [dict(decision_day=int(mask.index[row]), code=str(mask.columns[column]),
                   return_on_budget=float(labels[row, column]) if np.isfinite(labels[row, column]) else None)
              for row, column in zip(*np.nonzero(mask.to_numpy()))]
    return dict(selected_events=int(mask.to_numpy().sum()), signal_days=len(daily), outcomes=counts,
                finite_fraction=counts['finite_labels'] / counts['mature_decisions'] if counts['mature_decisions'] else 0.,
                daily_equal_weight_mean=float(daily.mean()) if len(daily) else None,
                daily_means={str(day): float(value) for day, value in daily.items()}, events=events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior results; use a fresh output')
    root = args.root
    inspection_path = root / 'earnings_forecast_q1_chain_financial_inspection.json'
    timing_path = root / 'earnings_forecast_q1_chain_audit_v2.json'
    inspection = json.loads(inspection_path.read_text(encoding='utf-8'))
    timing = json.loads(timing_path.read_text(encoding='utf-8'))
    for upstream in (inspection, timing):
        for path, digest in upstream['source_sha256'].items():
            if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
                raise ValueError('upstream source changed: ' + path)
    if not timing['summary']['requested_scope_checks_passed']:
        raise ValueError('requested disclosure scope failed validation')
    cache = root / 'supplemented_completed_view_2020'
    reference_path = root / 'daily_reference'
    panel = load_panel(cache, (2020, 2021))
    panel = panel.loc[panel.day.le(20210531)]
    reference = read_reference(reference_path, (2020, 2021))
    reference = reference.loc[reference.day.le(20210531)]
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    masks, selection_counts, decisions = selections(panel, timing['groups'], inspection['records'])
    reports = {}
    for name, mask in masks.items():
        labels, counts = marked_labels(panel, reference, mask, holding=5)
        reports[name] = summarize(labels, mask, counts)
        print(name, json.dumps({key: value for key, value in reports[name].items() if key not in ('events', 'daily_means')}), flush=True)
    control = reports['all_positive_growth']
    signal = reports['nonpositive_response']
    positive = reports['positive_response']
    paired = {day: value - control['daily_means'][day] for day, value in signal['daily_means'].items()
              if day in control['daily_means']}
    difference = float(np.mean(list(paired.values()))) if paired else None
    passed = (min(signal['selected_events'], positive['selected_events']) >= 30 and len(paired) >= 10
              and min(row['finite_fraction'] for row in reports.values()) >= .95
              and signal['daily_equal_weight_mean'] is not None and signal['daily_equal_weight_mean'] > 0
              and difference is not None and difference > 0)
    sources = [Path(__file__), inspection_path, timing_path, cache / 'view_manifest.json',
               Path(__file__).with_name('execution.py'), Path(__file__).with_name('execution_labels.py'),
               Path(__file__).with_name('forecast_timeline.py')]
    sources += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in (2020, 2021)]
    result = dict(conditional_date_availability_diagnostic=True, first_ever_disclosures_verified=False,
                  entry_window_end=20210430, panel_end=20210531, holding_sessions=5, reports=reports,
                  selection_counts=selection_counts, selection_decisions=decisions,
                  paired_signal_minus_control_daily_mean=difference, screen_passed=passed,
                  portfolio_backtest=False, after_tax_performance_verified=False,
                  source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
