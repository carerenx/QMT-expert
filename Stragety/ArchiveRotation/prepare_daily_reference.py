"""Extract trade status, exchange reference prices and turnover from a local snapshot."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days, validate_years


EXPECTED_SHA = '9e5d9d7386f695f5b255b4d44adb435aec410c5df4276f8db44be111deed0d35'
MEMBER = re.compile(r'raw/bars_daily/CN_(SSE_60\d{4}|SZSE_00\d{4})\.parquet')
GROWTH_MEMBER = re.compile(r'raw/bars_daily/CN_(SSE_688\d{3}|SZSE_30[01]\d{3})\.parquet')
FIELDS = ['date', 'close', 'preclose', 'volume', 'amount', 'adjustflag', 'turn', 'tradestatus', 'isST']


def read_reference(directory, years):
    years = tuple(years)
    validate_years(years)
    frame = pd.concat([pd.read_parquet(directory / f'{year}.parquet')
                       for year in years], ignore_index=True)
    validate_days(frame.day)
    return frame


def prepare(path, output, start, end, board='main'):
    validate_years((start, end))
    report = output / 'reference.json'
    if report.exists() and json.loads(report.read_text(encoding='utf-8')).get('board', 'main') != board:
        raise ValueError('use a separate daily reference directory for each board')
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != EXPECTED_SHA:
        raise ValueError('unexpected reference archive checksum')
    yearly = {year: [] for year in range(start, end + 1)}
    pattern = MEMBER if board == 'main' else GROWTH_MEMBER
    with tarfile.open(path) as archive:
        for member in archive:
            match = pattern.fullmatch(member.name)
            if not match:
                continue
            exchange, symbol = match[1].split('_')
            code = ('sh' if exchange == 'SSE' else 'sz') + symbol
            with archive.extractfile(member) as stream:
                frame = pd.read_parquet(BytesIO(stream.read()), columns=FIELDS,
                                        filters=[('date', '>=', f'{start}-01-01'),
                                                 ('date', '<=', f'{end}-12-31')])
            day = frame.date.str.replace('-', '', regex=False).astype('int32')
            frame = frame.loc[day.between(start * 10000, end * 10000 + 1231)].copy()
            if not len(frame):
                continue
            frame['day'] = day.loc[frame.index]
            if frame.day.duplicated().any():
                raise ValueError(f'duplicate daily reference date for {code}')
            for field in FIELDS[1:]:
                frame[field] = pd.to_numeric(frame[field], errors='coerce')
            frame = frame.loc[frame.adjustflag.eq(3)
                              & frame.tradestatus.isin([0, 1]) & frame.isST.isin([0, 1])].copy()
            frame['code'] = code
            frame['float_value_proxy'] = (100 * frame.amount / frame.turn).where(
                (frame.amount > 0) & (frame.turn > 0) & frame.tradestatus.eq(1))
            frame['float_value_proxy'] = frame.float_value_proxy.where(np.isfinite(frame.float_value_proxy))
            frame = frame.rename(columns={'close': 'daily_ref_close', 'volume': 'daily_ref_shares',
                                          'preclose': 'execution_preclose', 'tradestatus': 'trading',
                                          'isST': 'risk_warning'})
            frame = frame[['day', 'code', 'daily_ref_close', 'execution_preclose', 'daily_ref_shares',
                           'trading', 'risk_warning', 'float_value_proxy']]
            for year, rows in frame.groupby(frame.day // 10000):
                yearly[year].append(rows)
    output.mkdir(parents=True, exist_ok=True)
    audits = []
    for year, arrays in yearly.items():
        panel = pd.concat(arrays, ignore_index=True).sort_values(['day', 'code'])
        panel.to_parquet(output / f'{year}.parquet', index=False, compression='zstd')
        result = dict(year=year, symbols=panel.code.nunique(), status_rows=len(panel),
                      suspended=int(panel.trading.eq(0).sum()), st=int(panel.risk_warning.eq(1).sum()),
                      size_rows=int(panel.float_value_proxy.notna().sum()))
        audits.append(result)
        print(json.dumps(result), flush=True)
    (output / 'reference.json').write_text(json.dumps(dict(source=str(path), sha256=digest, board=board,
                                                          years=audits), indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--start', type=int, required=True)
    parser.add_argument('--end', type=int, required=True)
    parser.add_argument('--board', choices=('main', 'growth'), default='main')
    args = parser.parse_args()
    prepare(args.archive, args.output, args.start, args.end, args.board)


if __name__ == '__main__':
    main()
