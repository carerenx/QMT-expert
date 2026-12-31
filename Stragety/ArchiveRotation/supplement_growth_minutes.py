"""Offline gap fill for the separate 2020-2022 growth-board minute cache.

    python -m Stragety.ArchiveRotation.supplement_growth_minutes --supplement D:/BaiduNetdiskDownload/1463.A数据/A股分钟数据/1m_price_zip --root output/analysis/archive_rotation

Keep every old valid row unchanged. Read local day-Parquet ZIPs only for
missing active code/day keys, verify CRC, 240 minutes, OHLC, share units,
daily close and full-day shares including separate09:30 auction. Preserve
remaining gaps explicitly; no strategy results or all-history claims.
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.supplement_minutes import reduce_day
from Stragety.ArchiveRotation.verify_minute_drawdown import load_marks


def build_year(root, supplement, year):
    if year not in (2020, 2021, 2022):
        raise ValueError('fixed development years only')
    output = root / 'growth_completed_2020'
    target = output / f'{year}.json'
    if target.exists():
        raise ValueError('preserve the previous output')
    primary = root / 'growth_minutes_2020'
    base = pd.read_parquet(primary / f'{year}.parquet')
    reference = pd.read_parquet(root / 'growth_reference_2020' / f'{year}.parquet')
    keys = pd.MultiIndex.from_frame(base[['day', 'code']])
    active = reference.loc[reference.trading.eq(1)]
    missing = active.loc[~pd.MultiIndex.from_frame(active[['day', 'code']]).isin(keys)]
    groups = dict(tuple(missing.groupby('day')))
    added = []
    marks = []
    audit = Counter()
    rejected = []
    hashes = {}
    archive = supplement / f'{year}.zip'
    original_stat = archive.stat()
    with ZipFile(archive) as bundle:
        members = {int(Path(name).stem): name for name in bundle.namelist()
                   if Path(name).suffix == '.parquet' and Path(name).stem.isdecimal()}
        if any(day // 10000 != year for day in members):
            raise ValueError('unexpected year member before reading data')
        for cursor, (day, gap) in enumerate(sorted(groups.items())):
            if day not in members:
                rejected.extend(gap[['day', 'code']].assign(reason='missing_member').to_dict('records'))
                continue
            data = bundle.read(members[day])
            hashes[members[day]] = hashlib.sha256(data).hexdigest()
            external = [code[2:] + '.' + code[:2].upper() for code in gap.code]
            raw = pd.read_parquet(BytesIO(data), filters=[('code', 'in', external)],
                                  columns=['code', 'trade_time', 'open', 'high', 'low', 'close', 'vol', 'amount'])
            if raw.empty:
                continue
            bars, close_marks, counts = reduce_day(raw, int(day), set(), board='growth')
            audit.update(counts)
            if bars.empty:
                continue
            raw_codes = raw.code.str[-2:].str.lower() + raw.code.str[:6]
            full_shares = raw.assign(code=raw_codes).groupby('code').vol.sum()
            paired = bars.merge(gap, on=['day', 'code'], how='left', validate='one_to_one')
            units = np.isclose(raw.vol * raw.close, raw.amount, atol=100, rtol=.03)
            audit.update(unit_checks=len(units), unit_matches=int(units.sum()))
            valid = (np.isclose(paired.close, paired.daily_ref_close, atol=.011, rtol=0)
                     & np.isclose(paired.code.map(full_shares), paired.daily_ref_shares, atol=100, rtol=.0001)
                     & paired.trading.eq(1) & paired.risk_warning.isin([0, 1]))
            if units.mean() < .95:
                raise ValueError('supplement share/amount unit mismatch')
            rejected.extend(paired.loc[~valid, ['day', 'code']].assign(reason='daily_reference_mismatch').to_dict('records'))
            approved = bars.loc[valid].copy()
            added.append(approved)
            marks.append(close_marks.loc[close_marks.code.isin(approved.code)].copy())
            if cursor % 40 == 0:
                print(year, 'cursor', cursor, 'last day', day, flush=True)
    after = archive.stat()
    if (original_stat.st_size, original_stat.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('source archive changed')
    if not added:
        raise ValueError('no verified additions')
    extra = pd.concat(added, ignore_index=True)
    affected = set(extra.code)
    metadata = json.loads((primary / f'{year}.json').read_text(encoding='utf-8'))
    old_days = {code: group.day.tolist() for code, group in base.loc[base.code.isin(affected)].groupby('code')}
    old_marks = load_marks(Path(metadata['source']), affected, old_days)
    if old_marks:
        marks.append(pd.DataFrame([dict(day=day, code=code, closes=values) for (day, code), values in old_marks.items()]))
    panel = pd.concat([base, extra], ignore_index=True).sort_values(['day', 'code'])
    if panel.duplicated(['day', 'code']).any():
        raise ValueError('additions must not overwrite primary rows')
    remaining = active.loc[~pd.MultiIndex.from_frame(active[['day', 'code']]).isin(pd.MultiIndex.from_frame(panel[['day', 'code']]))]
    panel.to_parquet(output / f'{year}.parquet', index=False, compression='zstd')
    pd.concat(marks, ignore_index=True).to_parquet(output / f'{year}.marks.parquet', index=False, compression='zstd')
    metadata.update(supplement_source=str(archive), supplement_codes=sorted(affected), added_stock_days=len(extra),
                    symbols=panel.code.nunique(), kept=len(panel), missing_before=len(missing),
                    missing_after=remaining[['day', 'code']].to_dict('records'), rejected=rejected,
                    supplement_audit=dict(audit), raw_member_sha256=hashes, strategy_performance_tested=False,
                    source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in (
                        Path(__file__), Path(__file__).with_name('supplement_minutes.py'),
                        primary / f'{year}.parquet', root / 'growth_reference_2020' / f'{year}.parquet')})
    target.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(year, 'added', len(extra), 'remaining', len(remaining), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    output = args.root / 'growth_completed_2020'
    if output.exists():
        parser.error('use a fresh fixed output; do not overwrite prior audits')
    output.mkdir(parents=True)
    with ProcessPoolExecutor(max_workers=2) as pool:
        runs = [pool.submit(build_year, args.root, args.supplement, year) for year in (2020, 2021, 2022)]
        for run in runs:
            run.result()


if __name__ == '__main__':
    main()
