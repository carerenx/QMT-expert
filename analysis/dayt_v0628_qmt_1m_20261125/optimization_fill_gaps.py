"""Fetch only requested candidate gaps through QMT Pipe using the frozen universe."""
import argparse
import json
from pathlib import Path
import sys

import pandas as pd

DATA = Path(__file__).resolve().parent
ROOT = DATA.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'integrations/bigqmt_pipe/src')]
from bigqmt_signal_trader.xtquant_compat import BigQmtRpcClient, BigQmtXtData, load_client_config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('modes', nargs='+')
    args = parser.parse_args()
    desired = set()
    for mode in args.modes:
        path = DATA / 'optimizations' / mode / 'missing_minutes.json'
        if path.exists():
            desired.update(json.loads(path.read_text())['codes'])
    if not desired:
        return
    config = load_client_config()
    client = BigQmtRpcClient(account_id=config['account_id'], transport='pipe', timeout_seconds=20)
    client.call('ping', use_formula=False)
    api = BigQmtXtData(client)
    supplemental = DATA / 'optimizations' / 'supplemental'
    supplemental.mkdir(exist_ok=True)
    details_file = supplemental / 'candidate_details.json'
    factors_file = supplemental / 'candidate_factors.pkl'
    details = json.loads((details_file if details_file.exists() else DATA / details_file.name).read_text(encoding='utf-8'))
    factors = pd.read_pickle(factors_file if factors_file.exists() else DATA / factors_file.name)
    eligible = []
    for code in sorted(desired):
        if code not in details:
            details[code] = api.get_instrument_detail(code)
        name = str(details[code].get('InstrumentName') or '')
        if name and 'ST' not in name.upper() and '\u9000' not in name:
            eligible.append(code)
    for offset in range(0, len(eligible), 10):
        batch = eligible[offset:offset+10]
        missing = [code for code in batch if not (DATA / (code + '_1m_full.csv')).exists()]
        if missing:
            client.call('download_history_data2', {'stock_list': missing, 'period': '1m',
                'start_time': '20251125', 'end_time': '20261124'}, timeout_seconds=50, use_formula=False)
            frames = api.get_market_data_ex(field_list=['open', 'high', 'low', 'close', 'volume', 'amount'],
                stock_list=missing, period='1m', start_time='20251125', end_time='20261124',
                count=-1, dividend_type='none', fill_data=False, chunk_size=0, timeout_seconds=40,
                use_formula=False, heal=False, subscribe=False) or {}
            for code in missing:
                frame = frames.get(code)
                if frame is None or frame.empty:
                    raise RuntimeError('QMT returned no minutes for ' + code)
                frame.to_csv(DATA / (code + '_1m_full.csv'), index_label='time')
                print(code, len(frame), frame.index[0], frame.index[-1], flush=True)
        for code in batch:
            if code not in factors:
                factors[code] = api.get_divid_factors(code, '20251125', '20261124')
    details_file.write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding='utf-8')
    pd.to_pickle(factors, factors_file)
    print('Requested', len(desired), 'eligible', len(eligible), flush=True)


if __name__ == '__main__':
    main()
