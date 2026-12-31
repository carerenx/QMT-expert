"""Validate the new local 2026 day-partitioned archive; no strategy returns.

    python -m Stragety.ArchiveRotation.prepare_2026_minutes --archive D:/BaiduNetdiskDownload/1463.A数据/A股分钟数据/1m_price_zip/2026.zip --reference output/analysis/archive_rotation/daily_reference_2026 --output output/analysis/archive_rotation/minute_2026_auction_verified

Read only 2026 members. Verify source CRC on each read, actual dates, main
board 240-minute/OHLC/share units, daily close/volume and active/ST coverage.
Incomplete/mismatched stock-days remain explicit gaps, never suspensions.
This does not establish all-year coverage, corporate rights, taxes or returns.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.supplement_minutes import reduce_day


def member_days(names):
    members = {}
    for name in names:
        if name.endswith('/'):
            continue
        path = Path(name)
        if path.suffix != '.parquet' or not path.stem.isdecimal():
            raise ValueError('unexpected archive member: ' + name)
        day = int(path.stem)
        validate_days([day])
        if day // 10000 != 2026 or day in members:
            raise ValueError('duplicate or non-2026 minute member')
        members[day] = name
    if not members:
        raise ValueError('empty 2026 archive')
    return dict(sorted(members.items()))


def daily_checks(bars, reference, auction_shares):
    paired = bars.merge(reference, on=['day', 'code'], how='left', validate='one_to_one')
    paired['reference_status_known'] = paired.trading.isin([0, 1]) & paired.risk_warning.isin([0, 1])
    paired['reference_active'] = paired.trading.eq(1)
    paired['close_matches'] = np.isclose(paired.close, paired.daily_ref_close, atol=.011, rtol=0)
    full_shares = paired.volume * 100 + paired.code.map(auction_shares)
    paired['shares_match'] = np.isclose(full_shares, paired.daily_ref_shares, atol=100, rtol=.0001)
    columns = ['reference_status_known', 'reference_active', 'close_matches', 'shares_match']
    return paired[['day', 'code', *columns]], paired[columns].all(axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        raise ValueError('use a fresh output directory to preserve previous audits')
    reference_path = args.reference / '2026.parquet'
    reference = pd.read_parquet(reference_path)
    validate_days(reference.day)
    if not reference.day.floordiv(10000).eq(2026).all():
        raise ValueError('daily reference must contain only 2026')
    frames = []
    marks = []
    audit = Counter()
    problems = []
    raw_members = {}
    all_cache_keys = set()
    archive_stat = args.archive.stat()
    with ZipFile(args.archive) as bundle:
        members = member_days(bundle.namelist())
        days = set(members)
        expected_days = set(reference.loc[reference.day.between(min(days), max(days)) & reference.trading.eq(1), 'day'])
        if days != expected_days:
            raise ValueError('minute member calendar differs from active daily-reference calendar')
        for day, name in members.items():
            data = bundle.read(name)
            raw_members[name] = dict(sha256=hashlib.sha256(data).hexdigest(), crc=bundle.getinfo(name).CRC)
            frame = pd.read_parquet(BytesIO(data))
            if not frame.date.astype(str).eq(str(day)).all():
                raise ValueError('member actual date differs: ' + name)
            stamp = pd.to_datetime(frame.trade_time, errors='raise')
            if not stamp.dt.strftime('%Y%m%d').eq(str(day)).all():
                raise ValueError('member actual timestamp differs: ' + name)
            traded = frame.vol.gt(0) & frame.amount.gt(0)
            units = np.isclose(frame.loc[traded, 'vol'] * frame.loc[traded, 'close'],
                               frame.loc[traded, 'amount'], rtol=.03, atol=100)
            audit.update(amount_checks=len(units), amount_share_unit_matches=int(units.sum()))
            if not len(units) or units.mean() < .95:
                raise ValueError('minute amount/share unit mismatch: ' + name)
            bars, close_marks, counts = reduce_day(frame, day, set())
            audit.update(counts)
            auction = frame.loc[stamp.dt.hour.eq(9) & stamp.dt.minute.eq(30)].copy()
            auction['code'] = auction.code.str[-2:].str.lower() + auction.code.str[:6]
            if auction.code.duplicated().any():
                raise ValueError('duplicate opening-auction minute: ' + name)
            auction_shares = auction.set_index('code').vol
            checks, approved = daily_checks(bars, reference.loc[reference.day.eq(day)], auction_shares)
            bad = checks.loc[~approved]
            problems.extend(bad.to_dict('records'))
            frames.append(bars.loc[approved].copy())
            codes = set(bars.loc[approved, 'code'])
            marks.append(close_marks.loc[close_marks.code.isin(codes)].copy())
            all_cache_keys.update((day, code) for code in codes)
            (args.output / 'progress.json').write_text(json.dumps(dict(
                status='running', verified_members=len(raw_members), total_members=len(members),
                last_checked_day=day, accepted_stock_days=len(all_cache_keys), raw_members=raw_members,
                reference_mismatch_stock_days=problems), indent=2), encoding='utf-8')
            if len(raw_members) % 10 == 0:
                print('verified date', day, 'accepted stock-days', len(all_cache_keys), flush=True)
    current_stat = args.archive.stat()
    if (archive_stat.st_size, archive_stat.st_mtime_ns) != (current_stat.st_size, current_stat.st_mtime_ns):
        raise ValueError('minute archive changed during validation')
    panel = pd.concat(frames, ignore_index=True).sort_values(['day', 'code'])
    if panel.empty or panel.duplicated(['day', 'code']).any():
        raise ValueError('empty/duplicate approved minute stock-days')
    within = reference.loc[reference.day.between(min(days), max(days))]
    missing = within.loc[within.trading.eq(1) & ~within.set_index(['day', 'code']).index.isin(all_cache_keys)]
    panel.to_parquet(args.output / '2026.parquet', index=False, compression='zstd')
    pd.concat(marks, ignore_index=True).to_parquet(args.output / '2026.marks.parquet', index=False, compression='zstd')
    summary = dict(year=2026, source=str(args.archive), start=int(panel.day.min()), end=int(panel.day.max()),
                   supplement_source=str(args.archive), supplement_codes=sorted(panel.code.unique()),
                   acquired_at=datetime.now(timezone.utc).isoformat(), archive_size=archive_stat.st_size,
                   sessions=panel.day.nunique(), symbols=panel.code.nunique(), kept=len(panel), audit=dict(audit),
                   all_queried_member_crcs_and_dates_checked=True, raw_members=raw_members,
                   reference_mismatch_stock_days=problems,
                   missing_active_stock_days=missing[['day', 'code', 'risk_warning']].to_dict('records'),
                   daily_volume_comparison='regular_240_minutes_plus_separate_0930_auction_shares',
                   share_tolerance='100 shares absolute or 0.01 percent relative',
                   entire_2026_coverage_verified=False, strategy_performance_tested=False,
                   source_sha256={str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                                  for path in (Path(__file__), Path(__file__).with_name('supplement_minutes.py'),
                                               reference_path, args.reference / 'reference.json')})
    (args.output / '2026.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    (args.output / 'progress.json').write_text(json.dumps(dict(status='requested_scope_validation_complete',
        verified_members=len(raw_members), last_checked_day=max(days)), indent=2), encoding='utf-8')
    print(json.dumps({key: value for key, value in summary.items()
                      if key not in ('raw_members', 'source_sha256', 'missing_active_stock_days',
                                     'reference_mismatch_stock_days', 'supplement_codes')}))
    print('reference mismatches', len(problems), 'missing active stock-days', len(missing))


if __name__ == '__main__':
    main()
