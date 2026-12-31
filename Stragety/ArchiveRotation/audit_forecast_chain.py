"""Reconcile retrieved forecast history and build a conservative date ledger.

    python -m Stragety.ArchiveRotation.audit_forecast_chain --source output/analysis/archive_rotation/earnings_forecast_q1_chain_with_corrections --existing output/analysis/archive_rotation/earnings_forecast_pilot_collected output/analysis/archive_rotation/earnings_forecast_pilot_sz output/analysis/archive_rotation/earnings_forecast_q1_chain --calendar-cache output/analysis/archive_rotation/supplemented_completed_view_2020 --output output/analysis/archive_rotation/earnings_forecast_q1_chain_audit.json

Read and hash every original response/PDF, reconcile reported totals with
unique rows, all 34 monthly scopes, raw selected rows and known pilot files.
Use only observed 2020/2021 minute-cache dates for the date ledger. This
checks the requested retrieval scope, not the first-ever disclosure, every
possible title/category, financial accuracy or stock-specific minute coverage.
No performance is computed or financial signal approved for backtesting.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re

import pandas as pd

from Stragety.ArchiveRotation.collect_earnings_forecast_chain import qualifies, query_periods
from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.forecast_timeline import disclosure_groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--existing', type=Path, nargs='+', required=True)
    parser.add_argument('--calendar-cache', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    path = args.source / 'collection_manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if manifest['status'] != 'requested_query_pages_and_selected_downloads_complete':
        raise ValueError('collection has unresolved retrieval requirements')
    snapshot = args.source / 'collector_source_snapshot.py'
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != manifest['collector_sha256']:
        raise ValueError('collector snapshot differs from recorded source')
    scopes = {}
    selected = {}
    for query in manifest['queries']:
        raw = (args.source / query['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != query['sha256']:
            raise ValueError('raw query changed: ' + query['file'])
        payload = json.loads(raw)
        rows = payload.get('announcements') or []
        params = query['params']
        if (payload['totalAnnouncement'] != query['total'] or len(rows) != query['rows']
                or params['searchkey'] or set(params['category'].split(';')) != {
                    'category_yjygjxz_szsh', 'category_bcgz_szsh'}):
            raise ValueError('query metadata/scope mismatch')
        start, end = params['seDate'].split('~')
        scope = (params['plate'], start, end)
        scopes.setdefault(scope, []).append((params['pageNum'], query['total'], rows))
        for row in rows:
            if not qualifies(row['secCode'], row['announcementTitle']):
                continue
            match = re.fullmatch(r'finalpage/(\d{4}-\d{2}-\d{2})/(\d+)\.pdf', row['adjunctUrl'], re.IGNORECASE)
            if match is None or not start <= match[1] <= end:
                raise ValueError('raw selected filing outside the requested month')
            name = f'{row["secCode"]}_{match[1]}_{match[2]}.pdf'
            if name in selected:
                raise ValueError('duplicate selected original in raw query evidence')
            selected[name] = row
    expected_scopes = {(board, start, end) for board in ('sh', 'sz') for start, end in query_periods()}
    if scopes.keys() != expected_scopes:
        raise ValueError('requested monthly scopes not fully represented')
    raw_rows = 0
    for pages in scopes.values():
        pages.sort(key=lambda page: page[0])
        total = pages[0][1]
        unique = {(row['secCode'], row['adjunctUrl']) for _, _, rows in pages for row in rows}
        count = sum(len(rows) for _, _, rows in pages)
        if ([number for number, _, _ in pages] != list(range(1, max(1, (total + 29) // 30) + 1))
                or any(expected != total for _, expected, _ in pages) or count != total or len(unique) != total):
            raise ValueError('monthly pages/unique rows do not reconcile to the reported total')
        raw_rows += count
    notices = {notice['file']: notice for notice in manifest['notices']}
    if len(notices) != len(manifest['notices']) or notices.keys() != selected.keys():
        raise ValueError('archived originals do not match all raw selected filings')
    for name, notice in notices.items():
        row = selected[name]
        if (notice['code'] != row['secCode'] or notice['title'] != row['announcementTitle']
                or notice['publication_timestamp'] != row['announcementTime']
                or hashlib.sha256((args.source / name).read_bytes()).hexdigest() != notice['sha256']):
            raise ValueError('archived filing differs from raw evidence: ' + name)
    references = set()
    for directory in args.existing:
        prior = json.loads((directory / 'collection_manifest.json').read_text(encoding='utf-8'))
        for old in prior['notices']:
            name = old['file']
            if (name not in notices or notices[name]['sha256'] != old['sha256']
                    or notices[name]['acquired_at'] != old['acquired_at']
                    or hashlib.sha256((directory / name).read_bytes()).hexdigest() != old['sha256']):
                raise ValueError('known original/acquisition provenance not preserved: ' + name)
            references.add(name)
    calendar_paths = [args.calendar_cache / f'{year}.parquet' for year in (2020, 2021)]
    days = sorted(set(pd.concat([pd.read_parquet(p, columns=['day']) for p in calendar_paths]).day))
    validate_days(days)
    groups = disclosure_groups(manifest['notices'], days)
    summary = dict(monthly_scopes=len(scopes), original_query_pages=len(manifest['queries']), raw_query_rows=raw_rows,
                   selected_pdf_originals=len(notices), known_originals_rediscovered=len(references),
                   issuers=len({n['code'] for n in notices.values()}), publication_date_groups=len(groups),
                   revision_or_supplement_documents=sum(n['is_revision'] for n in notices.values()),
                   same_day_ambiguous_groups=sum(g['same_day_ambiguous'] for g in groups),
                   revisions_without_observed_original=sum(g['revision_without_observed_original'] for g in groups),
                   unscheduled_groups=sum(g['ready_day'] is None for g in groups),
                   earlier_than_old_pilot=sum(n['publication_date'] < '2021-04-01' for n in notices.values()),
                   later_than_old_pilot=sum(n['publication_date'] > '2021-04-15' for n in notices.values()),
                   requested_scope_checks_passed=True, entire_disclosure_history_verified=False,
                   stock_specific_minute_coverage_verified=False, after_tax_performance_verified=False)
    report = dict(summary=summary, groups=groups, source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__), Path(__file__).with_name('forecast_timeline.py'),
                  Path(__file__).with_name('collect_earnings_forecast_chain.py'), path, snapshot, *calendar_paths)})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
