"""Check whether the primary minute archive retained securities that later delisted."""

import argparse
import json
from pathlib import Path

import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--supplement', type=Path, action='append', default=[])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    observed = {}
    sessions = {}
    gaps = {}
    for path in sorted(args.cache.glob('[0-9][0-9][0-9][0-9].parquet')):
        year = int(path.stem)
        if year < MIN_YEAR:
            continue
        source = next((cache / path.name for cache in args.supplement
                       if (cache / f'{year}.json').exists()), path)
        frame = pd.read_parquet(source, columns=['code', 'day'])
        validate_days(frame.day)
        observed[year] = set(frame.code.unique())
        sessions[year] = int(frame.day.nunique())
        ref = pd.read_parquet(args.reference / path.name, columns=['code', 'day', 'trading'])
        validate_days(ref.day)
        active = ref.loc[ref.trading.eq(1), ['day', 'code']]
        checked = active.merge(frame, on=['day', 'code'], how='left',
                               indicator=True, validate='one_to_one')
        missing = checked.loc[checked['_merge'] == 'left_only']
        gaps[year] = dict(source=str(source), active_rows=len(active), missing_minutes=len(missing),
                          active_codes_wholly_absent=sorted(set(active.code) - observed[year]))
    if set(observed) != set(range(MIN_YEAR, 2026)):
        raise ValueError(f'expected audited caches for {MIN_YEAR}-2025')
    all_codes = set.union(*observed.values())
    result = dict(years=len(observed), trading_sessions=sum(sessions.values()),
                  unique_codes=len(all_codes), codes_absent_from_2025=sorted(all_codes - observed[2025]),
                  gaps=gaps)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    report = json.dumps(result, ensure_ascii=True, indent=2)
    args.output.write_text(report, encoding='utf-8')
    print({year: info['missing_minutes'] for year, info in gaps.items()})


if __name__ == '__main__':
    main()
