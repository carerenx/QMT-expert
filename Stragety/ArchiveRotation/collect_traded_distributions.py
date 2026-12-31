"""Expand public implementation notices to original-account traded issuers.

    python -m Stragety.ArchiveRotation.collect_traded_distributions --orders output/analysis/archive_rotation/v13/continuous_weight_equal_standard_orders.csv --existing output/analysis/archive_rotation/distribution_notices output/analysis/archive_rotation/distribution_notices_wide output/analysis/archive_rotation/distribution_notices_wide_000899 --output output/analysis/archive_rotation/distribution_notices_traded

Only 2020+ orders or dated --candidate-pool JSON inputs are accepted. Query 'implementation' broadly, archive
distribution titles only, and persist per-code outcomes. A collected issuer
does not prove a complete action catalogue or verified tax/receipt handling.
"""

import argparse
import json
from pathlib import Path

import pandas as pd
import requests

from Stragety.ArchiveRotation.collect_distribution_notices import collect
from Stragety.ArchiveRotation.date_scope import validate_days


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--orders', type=Path)
    source.add_argument('--candidate-pool', type=Path)
    parser.add_argument('--existing', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--end-date', default='2025-12-31')
    args = parser.parse_args()
    if args.orders is not None:
        orders = pd.read_csv(args.orders)
        validate_days(orders.day)
        codes = sorted({code[2:] for code in orders.code})
    else:
        pool = json.loads(args.candidate_pool.read_text(encoding='utf-8'))
        validate_days([pool['start'], pool['end']])
        codes = sorted(set(pool['codes']))
    prior = {path.name.split('_')[0] for folder in args.existing for path in folder.glob('*_manifest.json')}
    args.output.mkdir(parents=True, exist_ok=True)
    state_path = args.output / 'collection_state.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    if any(row.get('query_end_date', '2025-12-31') != args.end_date for row in state.values()):
        raise ValueError('use a fresh directory for a different announcement range')
    for code in codes:
        if code in prior or state.get(code, {}).get('status') == 'collected':
            continue
        try:
            collect(code, args.output, keyword='实施', end_date=args.end_date)
            state[code] = {'status': 'collected', 'coverage_complete': False, 'query_end_date': args.end_date}
        except (ValueError, requests.RequestException) as error:
            state[code] = {'status': 'failed', 'reason': str(error), 'query_end_date': args.end_date}
            print(code, 'failed:', error, flush=True)
            state_path.write_text(json.dumps(state, indent=2), encoding='utf-8')
            if isinstance(error, requests.RequestException):
                raise
        state_path.write_text(json.dumps(state, indent=2), encoding='utf-8')
    print('Issuer outcomes:', {status: sum(row['status'] == status for row in state.values())
                               for status in ('collected', 'failed')}, flush=True)


if __name__ == '__main__':
    main()
