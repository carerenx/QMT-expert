"""Offline payment-date sensitivity for frozen v31, not another strategy.

    python -m Stragety.ArchiveRotation.diagnose_month_turn_payment --root output/analysis/archive_rotation --output output/analysis/archive_rotation/v31_payment_sensitivity

Only2020-2022 data and original-checked known rights. 002037's2021 notice
has an inconsistent literal2020 payment year. Do not correct or confirm it.
Compare its cash becoming usable on the first open after ex-date with cash
remaining unspendable through the entire test. Known cash income remains
an asset in both. Require identical orders and daily total NAV to conclude
path invariance under intermediate cash availability. Different endpoints
are not return bounds. No tax or actual receipt verification, no live order.
See ArchiveRotation_v31_MonthTurn.md and the research record.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
import pymupdf

from Stragety.ArchiveRotation.ArchiveRotation_v31_MonthTurn import features, RULES
from Stragety.ArchiveRotation.distribution_book import Distribution, load_distributions
from Stragety.ArchiveRotation.execution import load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference
from Stragety.ArchiveRotation.verify_distribution_notices import normalized_notice_text, named_cash_terms


def uncertain_cash_terms(pages):
    """Verify the identified source conflict; never return a corrected pay date."""
    full = normalized_notice_text(pages)
    if '证券代码:002037' not in full or '不送红股' not in full or '不以资本公积转增股本' not in full:
        raise ValueError('expected identified cash-only issuer notice')
    values = []
    for label in ('股权登记日为:', '除权除息日为:', '现金红利将于'):
        match = re.search(label + r'(\d{4})年(\d{1,2})月(\d{1,2})日', full)
        if match is None:
            raise ValueError('explicit source date missing')
        values.append(int(f'{match[1]}{int(match[2]):02}{int(match[3]):02}'))
    cash = named_cash_terms(full)
    if values != [20210721, 20210722, 20200722] or abs(cash - .052) > 1e-12:
        raise ValueError('identified source conflict or cash terms changed')
    return dict(code='sz002037', announcement_day=20210714, record_day=values[0], ex_day=values[1],
                literal_cash_payment_day=values[2], gross_cash_per_share=cash,
                share_listing_day=None, capital_transfer_per_share=0.)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve previous outputs')
    root = args.root
    years = (2020, 2021, 2022)
    cache = root / 'supplemented_completed_view_2020'
    reference_path = root / 'daily_reference'
    event_path = root / 'distribution_candidates_v31_partial_reviewed_merged_v2.json'
    metadata_path = root / 'distribution_notices_v31_targeted/targeted_sources_additional.json'
    record, = json.loads(metadata_path.read_text(encoding='utf-8'))
    notice = record['notice']
    original = metadata_path.parent / notice['file']
    if hashlib.sha256(original.read_bytes()).hexdigest() != notice['sha256']:
        raise ValueError('original conflict source changed')
    with pymupdf.open(original) as pdf:
        terms = uncertain_cash_terms([page.get_text() for page in pdf])
    panel = load_panel(cache, years)
    reference = read_reference(reference_path, years)
    panel = panel.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    history = reference.loc[reference.code.eq(terms['code'])].sort_values('day')
    ex_reference = float(history.loc[history.day.eq(terms['ex_day']), 'execution_preclose'].iloc[0])
    prior = float(history.loc[history.day.lt(terms['ex_day']), 'daily_ref_close'].iloc[-1])
    if abs(prior - terms['gross_cash_per_share'] - ex_reference) > .011:
        raise ValueError('cash entitlement and observed reference disagree')
    score, gates = features(panel)
    suspended = set(reference.loc[reference.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    directories = [path for path in root.glob('distribution_notices*') if path.is_dir()]
    events = load_distributions(event_path, directories, reference)
    if any(event.code == terms['code'] and event.ex_day == terms['ex_day'] for event in events):
        raise ValueError('uncertain event must stay outside confirmed catalog')
    args.output.mkdir(parents=True)
    sources = [Path(__file__), Path(__file__).with_name('ArchiveRotation_v31_MonthTurn.py'),
               Path(__file__).with_name('execution.py'), Path(__file__).with_name('distribution_book.py'),
               Path(__file__).with_name('verify_distribution_notices.py'), event_path, metadata_path, original,
               cache / 'view_manifest.json']
    sources += [directory / f'{year}.parquet' for directory in (cache, reference_path) for year in years]
    (args.output / 'source_sha256.json').write_text(json.dumps({str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sources}, indent=2), encoding='utf-8')
    base_candidates = json.loads(event_path.read_text(encoding='utf-8'))['candidates']
    for case, payment in (('earliest_convention', terms['ex_day']), ('unspendable_to_end', 20221231)):
        assumed = Distribution(terms['code'], terms['announcement_day'], terms['record_day'], terms['ex_day'],
                               payment, None, terms['gross_cash_per_share'], 0., ex_reference,
                               'SENSITIVITY_ONLY:' + notice['file'] + ':' + case)
        directory = args.output / case
        directory.mkdir()
        candidate = dict(terms, cash_payment_day=payment, cash_payment_date_assumed=True,
                         review_status='sensitivity_only_not_a_confirmed_settlement_event', source_file=notice['file'])
        (directory / 'scenario_events.json').write_text(json.dumps(dict(candidates=base_candidates + [candidate],
            actual_payment_day_verified=False, scenario=case), indent=2), encoding='utf-8')
        for rule in RULES:
            run_splits(panel, {'turnover': score}, gates[rule.name], [rule], {'train': (20200101, 20221231)},
                       100_000, directory / rule.name, 'train', suspended, distribution_events=events + [assumed])
            path = directory / rule.name / 'train.json'
            results = json.loads(path.read_text())
            for result in results:
                result.update(cash_payment_date_sensitivity=case, actual_payment_day_verified=False,
                              after_tax_performance_verified=False, complete_performance_evidence=False)
            path.write_text(json.dumps(results, indent=2), encoding='utf-8')
    comparisons = []
    for rule in RULES:
        for scenario in ('standard', 'stress'):
            stem = f'train_{rule.name}_{scenario}'
            first = args.output / 'earliest_convention' / rule.name
            last = args.output / 'unspendable_to_end' / rule.name
            a = pd.read_csv(first / f'{stem}_orders.csv')
            b = pd.read_csv(last / f'{stem}_orders.csv')
            x = pd.read_csv(first / f'{stem}_equity.csv')
            y = pd.read_csv(last / f'{stem}_equity.csv')
            same_orders = a.equals(b)
            same_equity = x.day.equals(y.day) and np.allclose(x.equity, y.equity, rtol=0, atol=.005)
            comparisons.append(dict(rule=rule.name, scenario=scenario, orders_identical=same_orders,
                                    daily_equity_identical_within_half_cent=bool(same_equity),
                                    maximum_cash_difference=float((x.cash - y.cash).abs().max()),
                                    payment_path_invariance_verified=bool(same_orders and same_equity)))
    report = dict(comparisons=comparisons, identified_source_conflict=terms,
                   all_payment_paths_invariant=all(row['payment_path_invariance_verified'] for row in comparisons),
                   actual_payment_day_verified=False, after_tax_performance_verified=False,
                   minute_drawdown_verified=False, full_goal_achieved=False)
    (args.output / 'comparison.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
