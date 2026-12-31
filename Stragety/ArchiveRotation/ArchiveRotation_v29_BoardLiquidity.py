"""Offline board migration, fixed low-turnover ranking and risk gates.

Path discovery (not settled performance, not live trading):
    python -m Stragety.ArchiveRotation.ArchiveRotation_v29_BoardLiquidity --root output/analysis/archive_rotation --board growth --phase discover --output output/analysis/archive_rotation/v29_growth_discovery
Gross-rights check: use a NEW output, --phase rights --events PATH
--notices DIR [DIR ...]; original documents are mandatory.
Fractional-share sensitivity: add --fractional-allocation floor or ceiling
and use a separate NEW output for each. Default rejects unresolved fractions;
these scenarios do not establish actual allocations or bound portfolio returns.

Only2020-2022;60 complete closes, non-ST, price>=3, median20 turnover>=CNY5m,
positive float size. Rank lowest turnover; hold12, retain rank36, review5
sessions, daily equal-value refill/trim. Compare always-on with prior bottom
30% cohort reference-return index aboveMA20. Sell next09:32/buy09:33; actual
minute capacity, fees, board lots/T+1 and date-specific limits. Discovery
omits corporate rights ONLY to find paths; no after-tax or target claim.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.audit_held_distributions import audit
from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.distribution_book import load_distributions
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


RULES = tuple(Rule(name, 'turnover', 12, 5, threshold, daily_gate=bool(threshold),
                   retention_rank=36, replenish=True, trim_excess_fraction=0.)
              for name, threshold in (('migration_equal', 0), ('migration_ma20', .5)))


def features(panel):
    validate_days(panel.day)
    active = panel.loc[panel.trading.eq(1)]
    data = {key: active.pivot(index='day', columns='code', values=key)
            for key in ('close', 'risk_warning', 'turnover_proxy', 'float_value_proxy', 'execution_preclose')}
    turnover = data['turnover_proxy'].rolling(20).median()
    size = data['float_value_proxy'].rolling(20, min_periods=15).median()
    eligible = (data['close'].rolling(60).count().ge(60) & data['close'].ge(3)
                & data['risk_warning'].eq(0) & turnover.ge(50_000) & size.gt(0))
    ranks = turnover.where(eligible).rank(axis=1, pct=True)
    members = ranks.le(.30).shift(1, fill_value=False)
    returns = data['close'].div(data['execution_preclose'].where(data['execution_preclose'].gt(0))) - 1
    returns = returns.where(data['close'].shift().notna())
    cohort = returns.where(members).mean(axis=1)
    index = (1 + cohort).cumprod()
    days = pd.Index(sorted(panel.day.unique()))
    gates = {'migration_equal': pd.Series(1., index=days),
             'migration_ma20': index.gt(index.rolling(20).mean()).astype(float).reindex(days)}
    return (-ranks).reindex(days), gates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--board', choices=('main', 'growth'), required=True)
    parser.add_argument('--phase', choices=('discover', 'rights'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--events', type=Path)
    parser.add_argument('--notices', type=Path, nargs='+')
    parser.add_argument('--fractional-allocation', choices=('reject', 'floor', 'ceiling'), default='reject')
    args = parser.parse_args()
    if args.phase == 'rights' and (args.events is None or not args.notices):
        parser.error('rights phase requires normalized events and original notices')
    if args.output.exists():
        parser.error('preserve prior runs; supply a fresh output')
    root = args.root
    cache = root / ('growth_alias_verified_2020' if args.board == 'growth' else 'supplemented_completed_view_2020')
    references = root / ('growth_reference_2020' if args.board == 'growth' else 'daily_reference')
    if args.board == 'growth':
        coverage = json.loads((cache / 'coverage_audit.json').read_text())
        if not coverage['coverage_complete']:
            raise ValueError('growth active-day coverage must be verified first')
        for path, digest in coverage['source_sha256'].items():
            if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
                raise ValueError('growth coverage input changed: ' + path)
    years = (2020, 2021, 2022)
    panel = load_panel(cache, years)
    prefixes = ('sh688', 'sz300', 'sz301') if args.board == 'growth' else ('sh60', 'sz00')
    if not panel.code.str.startswith(prefixes).all():
        raise ValueError('mixed or unexpected board codes')
    reference = read_reference(references, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    score, gates = features(panel)
    events = load_distributions(args.events, args.notices, reference) if args.phase == 'rights' else None
    args.output.mkdir(parents=True)
    paths = [Path(__file__), Path(__file__).with_name('execution.py'), Path(__file__).with_name('distribution_book.py')]
    paths += [directory / f'{year}.parquet' for directory in (cache, references) for year in years]
    if args.events is not None:
        paths.append(args.events)
    (args.output / 'source_sha256.json').write_text(json.dumps({str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in paths}, indent=2), encoding='utf-8')
    pool_codes = set()
    gaps = []
    for rule in RULES:
        directory = args.output / rule.name
        print('PHASE', args.phase, 'corporate rights unsettled' if events is None else 'GROSS rights / tax unsettled', flush=True)
        run_splits(panel, {'turnover': score}, gates[rule.name], [rule], {'train': (20200101, 20221231)},
                   100_000, directory, 'train', suspended, distribution_events=events,
                   fractional_allocation=args.fractional_allocation)
        result_path = directory / 'train.json'
        results = json.loads(result_path.read_text())
        for result in results:
            result['phase'] = args.phase
            result['board'] = args.board
            result['after_tax_performance_verified'] = False
            result['complete_performance_evidence'] = False
            if events is None:
                result['return_basis'] = 'path_discovery_raw_prices_corporate_actions_unsettled'
            stem = f'train_{rule.name}_{"stress" if result["strict_limits"] else "standard"}'
            orders = pd.read_csv(directory / f'{stem}_orders.csv')
            nav = pd.read_csv(directory / f'{stem}_equity.csv')
            pool_codes.update(orders.code.str[2:])
            if events is None:
                gap = audit(nav, orders, reference, set(), {}, result['missing_writeoffs'])
                gap['scenario'] = stem
                gaps.append(gap)
        result_path.write_text(json.dumps(results, indent=2), encoding='utf-8')
    (args.output / 'held_reference_changes.json').write_text(json.dumps(gaps, indent=2), encoding='utf-8')
    (args.output / 'traded_issuer_pool.json').write_text(json.dumps(dict(start=20200103, end=20221230,
        codes=sorted(pool_codes), phase=args.phase, coverage_complete=False), indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
