"""Add wholly missing symbol-years from the local day-partitioned minute archive."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from Stragety.ArchiveRotation.date_scope import MIN_YEAR, validate_days, validate_years
from Stragety.ArchiveRotation.prepare_minutes import REGULAR_MINUTES


def reduce_day(frame, day, primary_codes, board='main'):
    validate_days((day,))
    code = frame.code
    if board not in ('main', 'growth'):
        raise ValueError('expected main or growth board')
    pattern = r'(60\d{4}\.SH|00\d{4}\.SZ)' if board == 'main' else r'(688\d{3}\.SH|30[01]\d{3}\.SZ)'
    frame = frame.loc[code.str.fullmatch(pattern, na=False)].copy()
    frame['code'] = frame.code.str[-2:].str.lower() + frame.code.str[:6]
    frame = frame.loc[~frame.code.isin(primary_codes)].copy()
    stamp = pd.to_datetime(frame.trade_time, errors='raise')
    if not stamp.dt.strftime('%Y%m%d').eq(str(day)).all():
        raise ValueError(f'date disagreement for {day}')
    frame['minute'] = stamp.dt.hour * 100 + stamp.dt.minute
    frame = frame.loc[frame.minute != 930].sort_values(['code', 'minute'])
    codes, starts, counts = np.unique(frame.code.to_numpy(), return_index=True, return_counts=True)
    complete = counts == len(REGULAR_MINUTES)
    indices = starts[complete, None] + np.arange(len(REGULAR_MINUTES))
    ordered = (frame.minute.to_numpy()[indices] == REGULAR_MINUTES).all(axis=1)
    o, h, low, c, shares = frame[['open', 'high', 'low', 'close', 'vol']].to_numpy()[
        indices[ordered]].transpose(2, 0, 1)
    sane = ((low > 0) & (low <= o) & (low <= c) & (h >= o) & (h >= c)
            & (shares >= 0) & np.isfinite(o + h + low + c + shares)).all(axis=1)
    traded = shares.sum(axis=1) > 0
    valid = sane & traded
    codes_valid = codes[complete][ordered][valid]
    o, h, low, c, shares = (field[valid] for field in (o, h, low, c, shares))
    v = shares / 100
    result = pd.DataFrame({
        'code': codes_valid, 'day': day, 'open': o[:, 0], 'high': h.max(axis=1),
        'low': low.min(axis=1), 'close': c[:, -1], 'volume': v.sum(axis=1),
        'turnover_proxy': (v * c).sum(axis=1),
    })
    for index, minute in enumerate(REGULAR_MINUTES[:10]):
        for field, array in [('open', o), ('high', h), ('low', low), ('volume', v)]:
            result[f'{field}_{minute}'] = array[:, index]
    marks = result[['code', 'day']].assign(closes=list(c))
    audit = Counter(seen=len(codes), incomplete=int((~complete).sum()),
                    bad_minutes=int((~ordered).sum()), bad_ohlc=int((~sane).sum()),
                    zero_volume=int((sane & ~traded).sum()), kept=len(result))
    return result, marks, audit


def compare_overlap(frame, reference, day):
    if reference.empty:
        return Counter()
    code = reference.code.str[2:] + '.' + reference.code.str[:2].str.upper()
    expected = reference.assign(code=code).set_index('code')
    observed = frame.loc[frame.code.isin(expected.index)].copy()
    observed['minute'] = pd.to_datetime(observed.trade_time).dt.strftime('%H%M').astype(int)
    quotes = observed.loc[observed.minute.isin((931, 932, 933, 1500))]
    wide = quotes.pivot(index='code', columns='minute', values=['open', 'close', 'vol'])
    paired = expected.index.intersection(wide.index)
    expected = expected.loc[paired]
    wide = wide.loc[paired]
    checks = Counter(sample_days=1, paired_symbol_days=len(paired))
    for minute in (932, 933):
        same_open = np.isclose(expected[f'open_{minute}'], wide['open', minute], rtol=0, atol=0.011)
        checks.update({f'open_{minute}_within_tick': int(same_open.sum())})
    same_close = np.isclose(expected.close, wide['close', 1500], rtol=0, atol=0.011)
    price_scale = np.isclose(expected.close, wide['close', 1500], rtol=.02, atol=.011)
    daily_shares = observed.loc[observed.minute != 930].groupby('code').vol.sum().reindex(paired)
    volume_scale = np.isclose(expected.volume * 100, daily_shares, rtol=.10, atol=100)
    traded = quotes.loc[(quotes.vol > 0) & (quotes.amount > 0)]
    units = np.isclose(traded.vol * traded.close, traded.amount, rtol=.03, atol=100)
    checks.update(close_within_tick=int(same_close.sum()), close_within_two_percent=int(price_scale.sum()),
                  daily_volume_within_ten_percent=int(volume_scale.sum()), amount_checks=len(units),
                  amount_matches_share_units=int(units.sum()))
    if not paired.size:
        raise ValueError(f'no shared symbols for reference check on {day}')
    return checks


def build_year(primary, supplement, output, year, primary_codes):
    validate_years((year,))
    report_path = output / f'{year}.json'
    if report_path.exists():
        print(f'{year}: cached', flush=True)
        return
    base = pd.read_parquet(primary / f'{year}.parquet')
    primary_days = sorted(base.day.unique())
    source = supplement / f'{year}.zip'
    returns = []
    closes = []
    audit = Counter()
    crosscheck = Counter()
    with ZipFile(source) as bundle:
        members = {int(Path(name).stem): name for name in bundle.namelist()
                   if Path(name).suffix == '.parquet' and Path(name).stem.isdecimal()}
        missing_days = sorted(int(day) for day in set(primary_days) - members.keys())
        common = sorted(set(primary_days).intersection(members))
        if not common:
            raise ValueError(f'no shared sessions for reference check in {year}')
        reference_days = set(common[::max(1, len(common) // 12)]) | {common[-1]}
        references = {day: group.sort_values('code').iloc[::35] for day, group in
                      base.loc[base.day.isin(reference_days)].groupby('day')}
        for index, day in enumerate(primary_days):
            if day not in members:
                continue
            quote = pd.read_parquet(BytesIO(bundle.read(members[day])),
                                    columns=['code', 'trade_time', 'open', 'high', 'low', 'close', 'vol', 'amount'])
            if day in references:
                crosscheck.update(compare_overlap(quote, references[day], day))
            bars, marks, counts = reduce_day(quote, day, primary_codes)
            audit.update(counts)
            if len(bars):
                returns.append(bars)
                closes.append(marks)
            if index and index % 60 == 0:
                print(f'{year} cursor={index} added_stock_days={audit["kept"]}', flush=True)
    if not returns:
        raise ValueError(f'no supplemental rows for {year}')
    paired = crosscheck['paired_symbol_days']
    if (not paired or min(crosscheck['close_within_two_percent'],
                          crosscheck['daily_volume_within_ten_percent']) < paired * .90
            or crosscheck['amount_matches_share_units'] < crosscheck['amount_checks'] * .95):
        raise ValueError(f'{year}: source price or share unit mismatch: {dict(crosscheck)}')
    added = pd.concat(returns, ignore_index=True)
    panel = pd.concat([base, added], ignore_index=True).sort_values(['day', 'code'])
    panel.to_parquet(output / f'{year}.parquet', index=False, compression='zstd')
    pd.concat(closes, ignore_index=True).to_parquet(output / f'{year}.marks.parquet',
                                                  index=False, compression='zstd')
    summary = json.loads((primary / f'{year}.json').read_text(encoding='utf-8'))
    summary.update(supplement_source=str(source), supplement_codes=sorted(set(added.code)),
                   supplement_missing_days=missing_days, supplement_audit=dict(audit),
                   overlap_crosscheck=dict(crosscheck), symbols=panel.code.nunique(), kept=len(panel))
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'{year}: {added.code.nunique()} added codes and {len(added)} stock-days; '
          f'{len(missing_days)} unmatched days; overlap={dict(crosscheck)}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--primary', type=Path, required=True)
    parser.add_argument('--supplement', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--years', type=int, nargs='+', required=True)
    parser.add_argument('--workers', type=int, default=3)
    args = parser.parse_args()
    validate_years(args.years)
    if args.output.resolve() == args.primary.resolve():
        parser.error('supplement output must be separate from the primary cache')
    args.output.mkdir(parents=True, exist_ok=True)
    primary_codes = set()
    for path in args.primary.glob('[0-9][0-9][0-9][0-9].parquet'):
        if MIN_YEAR <= int(path.stem):
            primary_codes.update(pd.read_parquet(path, columns=['code']).code.unique())
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        runs = [pool.submit(build_year, args.primary, args.supplement, args.output, year, primary_codes)
                for year in args.years]
        for run in runs:
            run.result()


if __name__ == '__main__':
    main()
