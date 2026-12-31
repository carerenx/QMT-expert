"""Extract post-2020 capitalization and valuation from the local daily archive.

    python -m Stragety.ArchiveRotation.prepare_fundamentals --archive PATH --reference output/analysis/archive_rotation/daily_reference --output output/analysis/archive_rotation/fundamentals_2020
"""

import argparse
import csv
import hashlib
from io import TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_DAY, validate_days, validate_years


MEMBER = re.compile(r'(60\d{4}\.SH|00\d{4}\.SZ)\.csv')
FIELDS = {
    'source_close': 6, 'pe_ttm': 16, 'pb': 17, 'ps_ttm': 19,
    'dividend_yield_ttm': 21, 'total_shares_10k': 22,
    'float_shares_10k': 23, 'total_value_10k': 25, 'float_value_10k': 26,
}


def number(value):
    try:
        result = float(value)
    except ValueError:
        return np.nan
    return result if np.isfinite(result) else np.nan


def load_fundamentals(directory, years):
    years = tuple(years)
    validate_years(years)
    capital = pd.concat([pd.read_parquet(directory / f'{year}.parquet',
                                        columns=['day', 'code', *FIELDS])
                         for year in years], ignore_index=True)
    validate_days(capital.day)
    for value, shares in [('total_value_10k', 'total_shares_10k'),
                          ('float_value_10k', 'float_shares_10k')]:
        matches = np.isclose(capital[value], capital.source_close * capital[shares], rtol=.001, atol=1)
        capital[value] = capital[value].where(matches & capital[shares].gt(0))
    return capital


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    years = {year: [] for year in range(2020, 2026)}
    files = 0
    with ZipFile(args.archive) as archive:
        members = [name for name in archive.namelist() if MEMBER.fullmatch(Path(name).name)]
        for name in members:
            match = MEMBER.fullmatch(Path(name).name)
            symbol, market = match[1].split('.')
            code = market.lower() + symbol
            with archive.open(name) as binary, TextIOWrapper(binary, encoding='utf-8-sig') as stream:
                reader = csv.reader(stream)
                header = next(reader)
                if len(header) != 30 or '总市值' not in header[25] or '总股本' not in header[22]:
                    raise ValueError(f'unexpected daily field layout for {code}')
                for row in reader:
                    day_text = row[2].replace('-', '')
                    if len(day_text) != 8 or not day_text.isdecimal():
                        raise ValueError(f'invalid daily date for {code}')
                    day = int(day_text)
                    # Discard out-of-scope rows before interpreting any quote.
                    if day < MIN_DAY or day > 20251231:
                        continue
                    values = [number(row[index]) for index in FIELDS.values()]
                    years[day // 10000].append((day, code, *values))
            files += 1
            if files % 500 == 0:
                print('daily members processed', files, flush=True)
    audit = []
    for year, rows in years.items():
        frame = pd.DataFrame(rows, columns=['day', 'code', *FIELDS])
        if frame.duplicated(['day', 'code']).any():
            raise ValueError(f'duplicate security dates in {year}')
        reference = pd.read_parquet(args.reference / f'{year}.parquet',
                                    columns=['day', 'code', 'daily_ref_close', 'trading'])
        comparison = frame.merge(reference, on=['day', 'code'], validate='one_to_one')
        active = comparison.loc[comparison.trading.eq(1)]
        quote_match = np.isclose(active.source_close, active.daily_ref_close, rtol=0, atol=.011)
        implied = frame.source_close * frame.total_shares_10k
        capital_match = np.isclose(implied, frame.total_value_10k, rtol=.001, atol=1)
        valid_cap = frame.total_value_10k.gt(0) & frame.total_shares_10k.gt(0)
        frame['total_value_yuan'] = frame.total_value_10k * 10_000
        frame.to_parquet(args.output / f'{year}.parquet', index=False, compression='zstd')
        record = dict(year=year, rows=len(frame), securities=frame.code.nunique(),
                      reference_active_pairs=len(active), reference_close_matches=int(quote_match.sum()),
                      capitalization_rows=int(valid_cap.sum()),
                      capitalization_identity_matches=int((capital_match & valid_cap).sum()))
        audit.append(record)
        print(json.dumps(record), flush=True)
    with args.archive.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    (args.output / 'source_audit.json').write_text(json.dumps(
        dict(source=str(args.archive), sha256=digest, files=files, annual_audit=audit,
             valuation_point_in_time_revisions_verified=False), indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
