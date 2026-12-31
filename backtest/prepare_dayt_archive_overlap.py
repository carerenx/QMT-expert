"""Build a restricted DayT minute diagnostic for the archive/QMT overlap.

The first replay day's frozen candidate roster limits the experiment. QMT
supplies the completed daily bars, names and corporate actions. The archive
supplies every execution minute. This is a diagnostic, not a historical
point-in-time market universe.
"""

import argparse
import json
from pathlib import Path

import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    def read_json(name):
        return json.loads((args.reference / name).read_text(encoding='utf-8'))

    def write_json(name, value):
        (args.output / name).write_text(json.dumps(value, indent=2), encoding='utf-8')

    coverage = read_json('daily_coverage.json')
    calendar = sorted(day for day in coverage['valid_by_day'] if '20251125' <= day <= '20251231')
    if not calendar or calendar[0] != '20251125' or calendar[-1] != '20251231':
        raise ValueError('reference does not span the archive overlap')
    candidates = read_json('candidate_superset.json')
    details = read_json('candidate_details.json')
    factors = pd.read_pickle(args.reference / 'candidate_factors.pkl')
    raw_daily = pd.read_pickle(args.reference / 'candidate_daily_raw.pkl')
    daily = pd.read_pickle(args.reference / 'daily_front.pkl')
    roster = {}
    excluded = {}
    expected_minutes = {
        (start + pd.Timedelta(minutes=minute)).strftime('%H%M')
        for start in (pd.Timestamp('09:30'), pd.Timestamp('13:00'))
        for minute in range(1, 121)
    }
    args.output.mkdir(parents=True, exist_ok=True)
    for code, days in candidates.items():
        if calendar[0] not in days:
            continue
        name = str(details.get(code, {}).get('InstrumentName') or '')
        if code not in factors or code not in raw_daily or code not in daily or not name:
            raise ValueError('missing QMT reference for ' + code)
        if 'ST' in name.upper() or '退' in name:
            continue
        symbol, market = code.split('.')
        path = args.archive / '2025_1min' / f'{market.lower()}{symbol}_2025.txt'
        frame = pd.read_csv(path, names=['code', 'day', 'minute', 'open', 'high', 'low', 'close', 'volume'],
                            header=0, dtype={'day': str, 'minute': str})
        frame = frame.loc[frame.day.isin(calendar) & (frame.minute != '0930')].copy()
        if not frame.code.eq(f'{market.lower()}{symbol}').all():
            raise ValueError('archive ticker mismatch for ' + code)
        if frame.duplicated(['day', 'minute']).any() or not frame.groupby('day').minute.agg(set).map(
                lambda value: value == expected_minutes).all():
            excluded[code] = 'minute gaps or duplicates'
            continue
        actual = set(frame.day)
        active = {day for day in calendar if day in raw_daily[code].index
                  and raw_daily[code].loc[day, 'volume'] > 0}
        if not active <= actual or not set(days).intersection(calendar) <= actual:
            excluded[code] = 'missing active trading session'
            continue
        closing = frame.loc[frame.minute == '1500'].set_index('day').close
        qmt_close = raw_daily[code].loc[sorted(active), 'close']
        if (closing.reindex(qmt_close.index).sub(qmt_close).abs() > 0.011).any():
            excluded[code] = 'archive close differs from unadjusted QMT close'
            continue
        frame['time'] = frame.day + frame.minute + '00'
        frame[['time', 'open', 'high', 'low', 'close', 'volume']].to_csv(
            args.output / (code + '_1m_full.csv'), index=False)
        roster[code] = sorted(set(days).intersection(calendar))

    if not roster:
        raise ValueError('empty overlap roster')
    write_json('candidate_superset.json', roster)
    write_json('excluded_archive_symbols.json', excluded)
    write_json('candidate_details.json', {code: details[code] for code in roster})
    write_json('daily_coverage.json', {
        'valid_by_day': {day: len(roster) for day in calendar},
        'universe': len(roster),
        'minute_source': '复盘大师 2025 minute archive with QMT daily and corporate-action reference',
    })
    for name, source in (('daily_front.pkl', daily), ('candidate_daily_raw.pkl', raw_daily),
                         ('candidate_factors.pkl', factors)):
        pd.to_pickle({code: source[code] for code in roster}, args.output / name)
    print(len(roster), 'symbols;', len(calendar), 'sessions; archive/QMT close checked')


if __name__ == '__main__':
    main()
