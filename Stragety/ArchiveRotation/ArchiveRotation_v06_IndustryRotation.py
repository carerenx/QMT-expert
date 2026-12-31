"""Rank sectors using point-in-time monthly classifications and past returns.

    python -m Stragety.ArchiveRotation.ArchiveRotation_v06_IndustryRotation --cache output/analysis/archive_rotation/minute_cache --daily-reference output/analysis/archive_rotation/daily_reference --industry-archive output/analysis/trend100_alternative_sources_20261102/a-share-raw-v0.tar --output output/analysis/archive_rotation/v06

Up to four stocks from each of three groups. Compare leading industries
with industry acceleration and a within-industry pullback entry. The last
two variants require 48% smoothed market breadth. T+1 minute execution uses
the historical trading status and reference close. See the research record.
"""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tarfile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days
from Stragety.ArchiveRotation.execution import Rule, load_panel, run_splits
from Stragety.ArchiveRotation.prepare_daily_reference import EXPECTED_SHA, read_reference


RULES = (
    Rule('industry_strength', 'strength', 12, 10, 0),
    Rule('industry_acceleration', 'acceleration', 12, 10, .48, daily_gate=True),
    Rule('industry_pullback', 'pullback', 12, 5, .48, daily_gate=True),
)


def read_industries(path, end):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != EXPECTED_SHA:
            raise ValueError('unexpected industry archive checksum')
    with tarfile.open(path) as archive:
        member = archive.extractfile('raw/industry_snapshots/industry_monthly.parquet')
        frame = pd.read_parquet(BytesIO(member.read()),
                                columns=['snapshot_date', 'updateDate', 'code', 'industry'],
                                filters=[('snapshot_date', '>=', f'{MIN_YEAR}-01-01'),
                                         ('snapshot_date', '<=', end)])
    if frame.duplicated(['snapshot_date', 'code']).any() or (frame.updateDate > frame.snapshot_date).any():
        raise ValueError('ambiguous or future-dated industry snapshots')
    frame['snapshot'] = frame.snapshot_date.str.replace('-', '', regex=False).astype('int32')
    frame['code'] = frame.code.str.replace('.', '', regex=False)
    validate_days(frame.snapshot)
    return frame[['snapshot', 'code', 'industry']].dropna()


def apply_industry_snapshots(universe, snapshots):
    days = pd.DataFrame({'day': np.sort(universe.day.unique())})
    release_days = snapshots[['snapshot']].drop_duplicates().sort_values('snapshot')
    release_days['snapshot'] = release_days.snapshot.astype(days.day.dtype)
    availability = pd.merge_asof(days, release_days, left_on='day', right_on='snapshot')
    return universe.merge(availability, on='day', how='left', validate='many_to_one').merge(
        snapshots, on=['snapshot', 'code'], how='inner', validate='many_to_one')


def grouped_scores(candidates, sectors, group_factor, stock_factor):
    leaders = sectors.loc[sectors.stocks.ge(15) & sectors.r20.gt(0)].copy()
    leaders = leaders.sort_values(['day', group_factor, 'industry'], ascending=[True, False, True])
    leaders['priority'] = leaders.groupby('day').cumcount()
    leaders = leaders.loc[leaders.priority < 3, ['day', 'industry', 'priority']]
    pool = candidates.dropna(subset=[stock_factor]).merge(
        leaders, on=['day', 'industry'], validate='many_to_one')
    pool = pool.sort_values(['day', 'industry', stock_factor, 'code'], ascending=[True, True, False, True])
    pool['rank'] = pool.groupby(['day', 'industry']).cumcount()
    pool = pool.loc[pool['rank'] < 4].copy()
    pool['score'] = -(pool['rank'] * 3 + pool.priority)
    return pool.pivot(index='day', columns='code', values='score')


def make_scores(panel, snapshots):
    active = panel.loc[panel.trading.eq(1) & panel.execution_preclose.gt(0)].copy()
    active['return'] = (active.close / active.execution_preclose - 1).clip(-.10, .10)
    matrix = active.pivot(index='day', columns='code', values='return')
    log_returns = np.log1p(matrix)
    r5 = log_returns.rolling(5).sum()
    r20 = log_returns.rolling(20).sum()
    r60 = log_returns.rolling(60).sum()
    value = active.pivot(index='day', columns='code', values='turnover_proxy').rolling(20).median()
    liquid = r60.notna() & value.ge(100_000)
    breadth = (r60 > 0).where(liquid).mean(axis=1).rolling(10).mean()
    features = pd.concat([r5.where(liquid).stack().rename('r5'),
                          r20.where(liquid).stack().rename('r20'),
                          r60.where(liquid).stack().rename('r60')], axis=1).dropna().reset_index()
    stocks = active.loc[active.risk_warning.eq(0) & active.close.ge(5), ['day', 'code']]
    candidates = stocks.merge(features, on=['day', 'code'], how='inner', validate='one_to_one')
    candidates = apply_industry_snapshots(candidates, snapshots)
    sectors = candidates.groupby(['day', 'industry'], as_index=False).agg(
        stocks=('r20', 'size'), r20=('r20', 'median'), r60=('r60', 'median'))
    sectors['acceleration'] = sectors.r20 - sectors.r60 / 3
    candidates['pullback'] = -candidates.r5
    scores = {
        'strength': grouped_scores(candidates, sectors, 'r20', 'r20'),
        'acceleration': grouped_scores(candidates, sectors, 'acceleration', 'r20'),
        'pullback': grouped_scores(candidates.loc[candidates.r60.gt(0) & candidates.r5.lt(0)],
                                   sectors, 'r20', 'pullback'),
    }
    days = pd.Index(sorted(panel.day.unique()))
    audit = dict(snapshots=snapshots.snapshot.nunique(), matched_stock_days=len(candidates),
                 first_scored_day=int(candidates.day.min()))
    return {key: frame.reindex(days) for key, frame in scores.items()}, breadth.reindex(days), audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--daily-reference', type=Path, required=True)
    parser.add_argument('--industry-archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--supplement', type=Path)
    args = parser.parse_args()
    years = range(MIN_YEAR, 2024)
    snapshots = read_industries(args.industry_archive, '2023-12-31')
    panel = load_panel(args.cache, years, args.supplement)
    refs = read_reference(args.daily_reference, years)
    panel = panel.merge(refs, on=['day', 'code'], how='left', validate='one_to_one')
    panel['previous_close'] = panel.groupby('code', sort=False).close.shift(1)
    suspensions = set(refs.loc[refs.trading.eq(0), ['day', 'code']].itertuples(index=False, name=None))
    scores, breadth, audit = make_scores(panel, snapshots)
    splits = {'train': (20200101, 20221231), 'validation': (20230101, 20231231)}
    run_splits(panel, scores, breadth, RULES, splits, 100_000, args.output, 'development', suspensions)
    (args.output / 'industry_audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    print(json.dumps(audit), flush=True)


if __name__ == '__main__':
    main()
