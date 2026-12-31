"""Build a causal signal and next-session execution cache from local minute bars."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_years


MAIN_BOARD = re.compile(r'(sh60\d{4}|sz00\d{4})_(\d{4})\.txt')
GROWTH_BOARDS = re.compile(r'(sh688\d{3}|sz30[01]\d{3})_(\d{4})\.txt')
FIELDS = ('day', 'minute', 'open', 'high', 'low', 'close', 'volume')
REGULAR_MINUTES = [
    hour * 100 + minute
    for hour, first, last in [(9, 31, 59), (10, 0, 59), (11, 0, 30),
                             (13, 1, 59), (14, 0, 59), (15, 0, 0)]
    for minute in range(first, last + 1)
]
LATE_SIGNAL = REGULAR_MINUTES.index(1454)
LATE_ENTRY = REGULAR_MINUTES.index(1455)
AFTERNOON_START = REGULAR_MINUTES.index(1430)


def read_symbol(stream, code, year):
    validate_years((year,))
    frame = pd.read_csv(stream, header=0, names=('ticker', *FIELDS), usecols=list(FIELDS),
                        dtype={'day': 'int32', 'minute': 'int16'})
    frame = frame.loc[frame.minute != 930]
    if frame.empty:
        return None, Counter(empty=1)
    if (frame.day // 10000 != year).any():
        raise ValueError(f'year mismatch for {code} {year}')

    price_columns = ['open', 'high', 'low', 'close', 'volume']
    stamps = frame.minute.to_numpy()
    day_values = frame.day.to_numpy()
    dates, starts, counts = np.unique(day_values, return_index=True, return_counts=True)
    complete = counts == len(REGULAR_MINUTES)
    starts = starts[complete]
    indices = starts[:, None] + np.arange(len(REGULAR_MINUTES))
    ordered = ((stamps[indices] == REGULAR_MINUTES).all(axis=1)
               & (day_values[indices] == dates[complete, None]).all(axis=1))
    values = frame[price_columns].to_numpy()[indices[ordered]]

    o, h, low, c, v = values.transpose(2, 0, 1)
    sane = (np.isfinite(values).all(axis=(1, 2))
            & ((low > 0) & (low <= o) & (low <= c) & (h >= o) & (h >= c) & (v >= 0)).all(axis=1))
    trading = v.sum(axis=1) > 0
    valid = sane & trading
    kept_dates = dates[complete][ordered][valid]
    o, h, low, c, v = (column[valid] for column in (o, h, low, c, v))
    result = pd.DataFrame({
        'code': code, 'day': kept_dates, 'open': o[:, 0], 'high': h.max(axis=1),
        'low': low.min(axis=1), 'close': c[:, -1], 'volume': v.sum(axis=1),
        'turnover_proxy': (v * c).sum(axis=1),
        'close_1430': c[:, AFTERNOON_START], 'close_1454': c[:, LATE_SIGNAL],
        'open_1455': o[:, LATE_ENTRY], 'volume_1454': v[:, LATE_SIGNAL],
        'high_through_1454': h[:, :LATE_ENTRY].max(axis=1),
        'low_through_1454': low[:, :LATE_ENTRY].min(axis=1),
        'turnover_through_1454': (v[:, :LATE_ENTRY] * c[:, :LATE_ENTRY]).sum(axis=1),
    })
    # A close signal can act only on a later session. Preserve actual bar prices,
    # highs, lows and volumes for limit-lock and fill-capacity checks.
    for i, minute in enumerate(REGULAR_MINUTES[:10]):
        for field, column in [('open', o), ('high', h), ('low', low), ('volume', v)]:
            result[f'{field}_{minute}'] = column[:, i]
    return result, Counter(days_seen=len(dates), incomplete=int((~complete).sum()),
                           bad_minutes=int((~ordered).sum()), bad_ohlc=int((~sane).sum()),
                           no_volume=int((sane & ~trading).sum()), kept=len(kept_dates))


def build_year(root, output, year, refresh, board='main'):
    validate_years((year,))
    target = output / f'{year}.parquet'
    report = output / f'{year}.json'
    if target.exists() and report.exists() and not refresh:
        cached_board = json.loads(report.read_text(encoding='utf-8')).get('board', 'main')
        if cached_board != board:
            raise ValueError(f'{year}: use a separate output directory for each board')
        print(f'{year}: cached', flush=True)
        return
    folder = root / f'{year}_1min'
    archive = root / f'{year}_1min.zip'
    frames = []
    audit = Counter()
    members = []
    if folder.is_dir():
        entries = sorted(p.name for p in folder.glob('*.txt'))
    else:
        with ZipFile(archive) as bundle:
            entries = sorted(bundle.namelist())
    pattern = MAIN_BOARD if board == 'main' else GROWTH_BOARDS
    for name in entries:
        parsed = pattern.fullmatch(Path(name).name)
        if parsed and int(parsed[2]) == year:
            members.append((name, parsed[1]))
    if not members:
        raise ValueError(f'no {board} stocks in {year}')
    seen = set()

    def consume(handle, code):
        if code in seen:
            raise ValueError(f'duplicate source member {code} {year}')
        seen.add(code)
        data, counts = read_symbol(handle, code, year)
        audit.update(counts)
        if data is not None and len(data):
            frames.append(data)

    if folder.is_dir():
        for name, code in members:
            with (folder / name).open('rb') as handle:
                consume(handle, code)
    else:
        with ZipFile(archive) as bundle:
            for name, code in members:
                with bundle.open(name) as handle:
                    consume(handle, code)
    panel = pd.concat(frames, ignore_index=True).sort_values(['day', 'code'])
    by_day = panel.groupby('day').size()
    summary = dict(year=year, board=board, source=str(folder if folder.is_dir() else archive),
                   files=len(seen), symbols=panel.code.nunique(), sessions=len(by_day),
                   start=int(by_day.index[0]), end=int(by_day.index[-1]),
                   min_symbols=int(by_day.min()), median_symbols=float(by_day.median()), **audit)
    staging = target.with_suffix('.tmp')
    panel.to_parquet(staging, index=False, compression='zstd')
    staging.replace(target)
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--start-year', type=int, required=True)
    parser.add_argument('--end-year', type=int, required=True)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--board', choices=('main', 'growth'), default='main')
    parser.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    validate_years((args.start_year, args.end_year))
    if args.start_year > args.end_year:
        parser.error('start year must not exceed end year')
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = [pool.submit(build_year, args.archive, args.output, year, args.refresh, args.board)
                for year in range(args.start_year, args.end_year + 1)]
        for run in runs:
            run.result()


if __name__ == '__main__':
    main()
