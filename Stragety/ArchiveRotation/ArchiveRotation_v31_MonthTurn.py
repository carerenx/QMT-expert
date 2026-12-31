"""Offline fixed month-turn liquidity rotation; no live trading command.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.ArchiveRotation_v31_MonthTurn --root output/analysis/archive_rotation --rule month_turn --output output/analysis/archive_rotation/v31_month_turn_candidate

For source-gap discovery only, use --phase discover and a fresh output;
this omits rights to locate needed notices, never to publish performance.
Rights check defaults to --phase rights; --events PATH selects a newly
reviewed catalog after supplementing sources, preserving previous outputs.
The month_turn candidate has no entitlement to the unresolved002037 event;
its actual gross-rights path needs no assumed payment date. The all-session
calendar_control still stops at that source gap; run the separate payment
sensitivity diagnostic to test whether cash availability affects its path.
Neither check settles dividend taxes. To reproduce
only source-gap discovery with a fresh directory:
    python -m Stragety.ArchiveRotation.ArchiveRotation_v31_MonthTurn --root output/analysis/archive_rotation --phase discover --output output/analysis/archive_rotation/v31_month_turn_discovery_repeat

Only2020-2022 main board; non-ST,60 complete closes,price>=5,median20
turnover>=CNY10m,bottom30% eligible turnover. Hold12 lowest turnover,
retain36,review/refill/trim daily. Compare always-on with exposure only from
last monthly trading day through next month's third session; fourth morning
and other sessions attempt liquidation, keep blocked shares and retry daily.
Prior-close signals sell next09:32/buy09:33; actual fees,2% minute capacity,
T+1,lots and limits. Source-checked scheduled gross distributions, tax
unsettled; unknown held reference changes stop. Last incomplete calendar
window cannot initiate trades. See ArchiveRotation_v31_MonthTurn.md.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.audit_held_distributions import audit
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, 'turnover', 12, 1, .5, daily_gate=True, retention_rank=36,
                   replenish=True, trim_excess_fraction=0.) for name in ('calendar_control', 'month_turn'))


def features(panel):
    validate_days(panel.day)
    if not panel.code.str.startswith(('sh60', 'sz00')).all():
        raise ValueError('fixed main-board universe required')
    days = pd.Index(sorted(panel.day.unique()), name='day')
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key).reindex(days)
            for key in ('close', 'risk_warning', 'turnover_proxy')}
    turnover = data['turnover_proxy'].rolling(20).median()
    eligible = (data['close'].rolling(60).count().eq(60) & data['close'].ge(5)
                & data['risk_warning'].eq(0) & turnover.ge(100_000))
    ranks = turnover.where(eligible).rank(axis=1, pct=True)
    score = -ranks.where(ranks.le(.30))
    exposure = pd.Series(0., index=days)
    # Recognize month-end from the next observed calendar month; no price or
    # volume of any future session is consulted. Omit incomplete final window.
    for entry in range(len(days) - 4):
        if days[entry] // 100 != days[entry + 1] // 100:
            exposure.iloc[entry:entry + 4] = 1.
    gates = dict(calendar_control=pd.Series(1., index=days),
                 month_turn=exposure.shift(-1, fill_value=0.))
    return score, gates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--phase', choices=('discover', 'rights'), default='rights')
    parser.add_argument('--events', type=Path)
    parser.add_argument('--rule', choices=tuple(rule.name for rule in RULES))
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior outputs')
    root = args.root
    cache = root / 'supplemented_completed_view_2020'
    reference_path = root / 'daily_reference'
    event_path = args.events or root / 'distribution_candidates_v31_partial_reviewed_merged_v2.json'
    names = ('distribution_notices', 'distribution_notices_wide', 'distribution_notices_wide_000899',
             'distribution_notices_traded', 'distribution_notices_possible', 'distribution_notices_v25',
             'distribution_notices_v25_probe_bare', 'distribution_notices_v25_missing_title',
             'distribution_notices_v28', 'distribution_notices_v30_wide', 'distribution_notices_v31',
             'distribution_notices_v31_retry', 'distribution_notices_v31_narrow', 'distribution_notices_v31_targeted')
    years = (2020, 2021, 2022)
    panel = load_panel(cache, years)
    reference = read_reference(reference_path, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    score, gates = features(panel)
    events = load_distributions(event_path, [root / name for name in names], reference) if args.phase == 'rights' else None
    args.output.mkdir(parents=True)
    sources = [Path(__file__), Path(__file__).with_name('execution.py'),
               Path(__file__).with_name('distribution_book.py'),
               Path(__file__).with_name('verify_distribution_notices.py'), cache / 'view_manifest.json']
    if args.phase == 'rights':
        sources.append(event_path)
    sources += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in years]
    (args.output / 'source_sha256.json').write_text(json.dumps({str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sources}, indent=2), encoding='utf-8')
    gaps = []
    for rule in RULES:
        if args.rule is not None and rule.name != args.rule:
            continue
        run_splits(panel, {'turnover': score}, gates[rule.name], [rule], {'train': (20200101, 20221231)},
                   100_000, args.output / rule.name, 'train', suspended, distribution_events=events)
        result_path = args.output / rule.name / 'train.json'
        results = json.loads(result_path.read_text(encoding='utf-8'))
        for result in results:
            result.update(phase=args.phase, after_tax_performance_verified=False,
                          complete_performance_evidence=False)
            if events is None:
                result['return_basis'] = 'path_discovery_only_corporate_actions_unsettled'
                stem = f'train_{rule.name}_{"stress" if result["strict_limits"] else "standard"}'
                orders = pd.read_csv(args.output / rule.name / f'{stem}_orders.csv')
                nav = pd.read_csv(args.output / rule.name / f'{stem}_equity.csv')
                gap = audit(nav, orders, reference, set(), {}, result['missing_writeoffs'])
                gap['account'] = stem
                gaps.append(gap)
        result_path.write_text(json.dumps(results, indent=2), encoding='utf-8')
    if events is None:
        (args.output / 'held_reference_changes.json').write_text(json.dumps(gaps, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
