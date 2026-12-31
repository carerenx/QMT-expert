"""Offline historical-capacity new-entry filter; no live command.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.ArchiveRotation_v30_EntryCapacity --root output/analysis/archive_rotation --output output/analysis/archive_rotation/v30_entry_capacity

Only2020-2022 main board,60 complete closes, non-ST,price>=3, median20
turnover>=CNY5m,positive float size. Lowest turnover,12 names,retain36,
review5 sessions,daily equal-value refill/trim. Prior bottom30% cohort
reference-return index aboveMA20. Compare identical control with NEW entries
allowed only when median20(min(volume09:32,volume09:33))>=50 hands:
at2% participation this supports100 shares. No current-session volume is
used in signals. Existing holding retention/refill is not capacity-filtered.
Next09:32 sell/09:33 buy; actual minute capacity,T+1,lots,fees and limits.
Original distribution PDFs rechecked; scheduled gross rights included,
dividend tax unsettled. Unknown held reference changes stop the run.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, 'turnover', 12, 5, .5, daily_gate=True, retention_rank=36,
                   replenish=True, trim_excess_fraction=0.) for name in ('capacity_control', 'capacity_entry'))


def features(panel):
    validate_days(panel.day)
    if not panel.code.str.startswith(('sh60', 'sz00')).all():
        raise ValueError('100-share filter requires the fixed main-board universe')
    active = panel.loc[panel.trading.eq(1)]
    keys = ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy', 'execution_preclose',
            'volume_932', 'volume_933')
    data = {key: active.pivot(index='day', columns='code', values=key) for key in keys}
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    ranks = turnover.where(eligible).rank(axis=1, pct=True)
    members = ranks.le(.30).shift(1, fill_value=False)
    returns = data['close'].div(data['execution_preclose'].where(data['execution_preclose'].gt(0))) - 1
    returns = returns.where(data['close'].shift().notna())
    index = (1 + returns.where(members).mean(axis=1)).cumprod()
    gate = index.gt(index.rolling(20).mean()).astype(float)
    minimum = np.minimum(data['volume_932'], data['volume_933'])
    entry = minimum.where(minimum.ge(0) & np.isfinite(minimum)).rolling(20).median().ge(50)
    days = pd.Index(sorted(panel.day.unique()))
    return (-ranks).reindex(days), gate.reindex(days), entry.reindex(days, fill_value=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior runs; supply a fresh output')
    root = args.root
    years = (2020, 2021, 2022)
    cache = root / 'supplemented_completed_view_2020'
    reference_path = root / 'daily_reference'
    event_path = root / 'distribution_candidates_v30_sections_merged.json'
    names = ('distribution_notices', 'distribution_notices_wide', 'distribution_notices_wide_000899',
             'distribution_notices_traded', 'distribution_notices_possible', 'distribution_notices_v25',
             'distribution_notices_v25_probe_bare', 'distribution_notices_v25_missing_title', 'distribution_notices_v28',
             'distribution_notices_v30_wide')
    panel = load_panel(cache, years)
    reference = read_reference(reference_path, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    score, gate, entry = features(panel)
    events = load_distributions(event_path, [root / name for name in names], reference)
    args.output.mkdir(parents=True)
    sources = [Path(__file__), Path(__file__).with_name('execution.py'),
               Path(__file__).with_name('distribution_book.py'), Path(__file__).with_name('verify_distribution_notices.py'),
               event_path, cache / 'view_manifest.json']
    sources += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in years]
    (args.output / 'source_sha256.json').write_text(json.dumps({str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sources}, indent=2), encoding='utf-8')
    run_splits(panel, {'turnover': score}, gate, RULES, {'train': (20200101, 20221231)},
               100_000, args.output, 'train', suspended, distribution_events=events,
               new_entry_masks={'capacity_entry': entry})
    result_path = args.output / 'train.json'
    results = json.loads(result_path.read_text())
    codes = set()
    for result in results:
        result.update(after_tax_performance_verified=False, complete_performance_evidence=False)
        stem = f'train_{result["rule"]}_{"stress" if result["strict_limits"] else "standard"}'
        orders = pd.read_csv(args.output / f'{stem}_orders.csv')
        codes.update(orders.code.str[2:])
    result_path.write_text(json.dumps(results, indent=2), encoding='utf-8')
    (args.output / 'traded_issuer_pool.json').write_text(json.dumps(dict(start=20200103, end=20221230,
        codes=sorted(codes), coverage_complete=False), indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
