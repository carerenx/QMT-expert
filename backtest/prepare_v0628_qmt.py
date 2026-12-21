"""QMT-only full-universe diagnostic data preparation, never submits orders.

python -m backtest.prepare_v0628_qmt --output analysis/dayt_v0628_qmt_1m_20261125
Current universe/status introduces survivorship bias. Minute downloads are
limited to a conservative daily-OHLC superset of possible seed candidates.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'integrations/bigqmt_pipe/src'))
from bigqmt_signal_trader.xtquant_compat import BigQmtRpcClient, BigQmtXtData, load_client_config
from Stragety.MiniQMT_Stragety.core.ma5_ma20_seed_selection import is_main_board


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--refresh-daily', action='store_true')
    parser.add_argument('--candidate-through', default='20251201')
    parser.add_argument('--missing-manifest', type=Path)
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    client = BigQmtRpcClient(account_id=load_client_config()['account_id'], timeout_seconds=20)
    api = BigQmtXtData(client)
    sector = '\u6caa\u6df1A\u80a1'
    codes = sorted(c for c in client.call('get_stock_list_in_sector', {'sector_name': sector}, use_formula=False) if is_main_board(c))
    dates = api.get_trading_dates('SH', start_time='20240101', end_time='20261124')
    dates = sorted({datetime.fromtimestamp(d / 1000).strftime('%Y%m%d') if isinstance(d, (int, float)) else str(d)[:8] for d in dates})
    save(out / 'calendar.json', dates)
    save(out / 'current_universe.json', codes)
    daily_path = out / 'daily_front.pkl'
    frames = pd.read_pickle(daily_path) if daily_path.exists() else {}
    def read(batch, period, start, end, dividend):
        return api.get_market_data_ex(field_list=['open', 'high', 'low', 'close', 'volume', 'amount'], stock_list=batch,
            period=period, start_time=start, end_time=end, count=-1, dividend_type=dividend, fill_data=False,
            chunk_size=0, timeout_seconds=20, use_formula=False, heal=False, subscribe=False) or {}
    missing = codes if args.refresh_daily else [code for code in codes if code not in frames]
    for offset in range(0, len(missing), 40):
        batch = missing[offset:offset + 40]
        if args.refresh_daily:
            client.call('download_history_data2', {'stock_list': batch, 'period': '1d',
                'start_time': '20240901', 'end_time': '20261124'}, timeout_seconds=40, use_formula=False)
        frames.update(read(batch, '1d', '20240901', '20261124', 'front'))
        pd.to_pickle(frames, daily_path)
        print('DAILY', offset + len(batch), '/', len(missing), 'stored', len(frames), flush=True)
    candidates = {}
    coverage = {day: 0 for day in dates if '20251125' <= day <= '20261124'}
    expected = {day: dates[max(0, i - 19):i] for i, day in enumerate(dates) if day in coverage}
    for code, original in frames.items():
        f = original.copy()
        f.index = f.index.astype(str).str[:8]
        f = f.sort_index()
        previous = f.close.shift(1)
        tr = pd.concat([f.high - f.low, (f.high - previous).abs(), (f.low - previous).abs()], axis=1).max(axis=1)
        atr = tr.rolling(14).mean().shift(1) / previous * 100
        ceilings = .97 * f.close.rolling(4).sum().shift(1) / 4.03
        floors = f.close.rolling(19).mean().shift(1)
        good = ((f[['high', 'low', 'close']] > 0).all(axis=1)
                & (f.high >= f.close) & (f.close >= f.low)).rolling(19).sum().shift(1)
        indices = list(f.index)
        for i in range(19, len(f)):
            day = f.index[i]
            if day not in coverage:
                continue
            if indices[i - 19:i] != expected[day]:
                continue
            if good.iloc[i] != 19:
                continue
            coverage[day] += 1
            atr_pct = atr.iloc[i]
            ceiling = ceilings.iloc[i]
            floor = floors.iloc[i]
            # Using today's full high/low ONLY to fetch a superset, never to decide a trade.
            if atr_pct >= 7 and floor < ceiling and f.iloc[i].low < ceiling and f.iloc[i].high > floor:
                candidates.setdefault(code, []).append(day)
    save(out / 'daily_coverage.json', {'universe': len(codes), 'valid_by_day': coverage})
    save(out / 'candidate_superset.json', candidates)
    print('POTENTIAL', len(candidates), 'symbols', sum(map(len, candidates.values())), 'symbol-days', flush=True)
    raw_path = out / 'candidate_daily_raw.pkl'
    raw = pd.read_pickle(raw_path) if raw_path.exists() else {}
    candidate_codes = [code for code in candidates if code not in raw]
    for offset in range(0, len(candidate_codes), 40):
        raw.update(read(candidate_codes[offset:offset + 40], '1d', '20240901', '20261124', 'none'))
    pd.to_pickle(raw, raw_path)
    factor_path = out / 'candidate_factors.pkl'
    factors = pd.read_pickle(factor_path) if factor_path.exists() else {}
    details = {}
    requested = None
    if args.missing_manifest:
        request = json.loads(args.missing_manifest.read_text())
        requested = set(request.get('codes') or [request['code']])
    detail_path = out / 'candidate_details.json'
    if detail_path.exists():
        details = json.loads(detail_path.read_text(encoding='utf-8'))
    for code, days in candidates.items():
        if requested is not None and code not in requested:
            continue
        if requested is None and min(days) > args.candidate_through:
            continue
        if code not in details:
            details[code] = api.get_instrument_detail(code)
            save(detail_path, details)
        name = str(details[code].get('InstrumentName') or '')
        if not name or 'ST' in name.upper() or '\u9000' in name:
            continue
        if code not in factors:
            factors[code] = api.get_divid_factors(code, '20251125', '20261124')
            pd.to_pickle(factors, factor_path)
        target = out / (code + '_1m_full.csv')
        if target.exists():
            continue
        reply = client.call('download_history_data2', {'stock_list': [code], 'period': '1m',
            'start_time': '20251125', 'end_time': '20261124'}, timeout_seconds=40, use_formula=False)
        f = read([code], '1m', '20251125', '20261124', 'none').get(code)
        if f is None or f.empty:
            save(out / 'minute_failure.json', {'code': code, 'download_reply': reply})
            raise RuntimeError('QMT minute download did not provide valid rows: ' + code)
        f.to_csv(target, index_label='time')
        print('MINUTE', code, len(f), str(f.index[0]), str(f.index[-1]), flush=True)


if __name__ == '__main__':
    main()
