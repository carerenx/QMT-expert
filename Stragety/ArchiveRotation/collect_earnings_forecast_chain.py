"""Archive the permitted-date search history for dedicated 2021Q1 forecasts.

    python -m Stragety.ArchiveRotation.collect_earnings_forecast_chain --existing output/analysis/archive_rotation/earnings_forecast_pilot_collected output/analysis/archive_rotation/earnings_forecast_pilot_sz output/analysis/archive_rotation/earnings_forecast_q1_chain --output output/analysis/archive_rotation/earnings_forecast_q1_chain_with_corrections

Query both exchanges by forecast AND supplement/correction categories, with no keyword, in disjoint
monthly windows from 2020-01-01 through 2021-05-15. Keep only main-board
2021Q1 dedicated forecast/increase/decrease/profit/loss titles, including
corrections/supplements. The financial comparison is 2020Q1. Do not interpret
other fiscal periods returned as query metadata. Reused PDFs retain their
original acquisition time and hash. Check that all known pilot originals
are rediscovered. Neither pagination nor this reference check proves the
entire disclosure history or a trading strategy. No Redis or trading RPCs.
Use a fresh output directory on rerun; prior snapshots are not overwritten.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from calendar import monthrange
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import pymupdf
import requests


def query_periods():
    periods = []
    for year in (2020, 2021):
        for month in range(1, 13 if year == 2020 else 6):
            last = 15 if year == 2021 and month == 5 else monthrange(year, month)[1]
            periods.append((f'{year}-{month:02}-01', f'{year}-{month:02}-{last:02}'))
    return periods


def qualifies(code, title):
    return bool(re.fullmatch(r'(?:60|00)\d{4}', code)
                and re.search(r'2021(?:年(?:度)?)?第?[一1]季度', title)
                and re.search(r'业绩预(?:告|增|减|盈|亏)', title) and '说明会' not in title)


def collect(output, existing):
    if (output / 'collection_manifest.json').exists():
        raise ValueError('use a fresh output directory to preserve earlier source snapshots')
    output.mkdir(parents=True, exist_ok=True)
    source_code = Path(__file__).read_bytes()
    (output / 'collector_source_snapshot.py').write_bytes(source_code)
    originals = {}
    for directory in existing:
        prior = json.loads((directory / 'collection_manifest.json').read_text(encoding='utf-8'))
        for notice in prior['notices']:
            if notice['file'] in originals and originals[notice['file']][1]['sha256'] != notice['sha256']:
                raise ValueError('conflicting known original: ' + notice['file'])
            originals[notice['file']] = (directory / notice['file'], notice)
    headers = {'Referer': 'https://www.cninfo.com.cn/', 'User-Agent': 'Mozilla/5.0'}
    notices = {}
    manifest = dict(status='incomplete', start='2020-01-01', end='2021-05-15',
                    fiscal_period='2021Q1', comparison_period='2020Q1', queries=[],
                    completed_queries=[], known_reference_count=len(originals), coverage_complete=False,
                    collector_sha256=hashlib.sha256(source_code).hexdigest(),
                    category_sources=['category_yjygjxz_szsh', 'category_bcgz_szsh'])
    manifest_path = output / 'collection_manifest.json'

    def persist():
        manifest['notices'] = list(notices.values())
        temporary = manifest_path.with_suffix('.tmp')
        temporary.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        temporary.replace(manifest_path)

    try:
        for board, column in (('sh', 'sse'), ('sz', 'szse')):
            for start, end in query_periods():
                query_id = f'{board}_{start[:7]}'
                seen = set()
                expected = None
                page = 1
                while True:
                    params = dict(pageNum=page, pageSize=30, column=column, tabName='fulltext', plate=board,
                                  stock='', searchkey='', category='category_yjygjxz_szsh;category_bcgz_szsh',
                                  seDate=f'{start}~{end}', isHLtitle='false')
                    response = requests.post('https://www.cninfo.com.cn/new/hisAnnouncement/query',
                                             data=params, headers=headers, timeout=25)
                    response.raise_for_status()
                    acquired = datetime.now(timezone.utc).isoformat()
                    path = output / f'{query_id}_query_{page}.json'
                    path.write_bytes(response.content)
                    data = response.json()
                    rows = data.get('announcements') or []
                    total = data['totalAnnouncement']
                    manifest['queries'].append(dict(file=path.name, params=params, total=total,
                        expected_population=expected, rows=len(rows), acquired_at=acquired,
                        sha256=hashlib.sha256(response.content).hexdigest()))
                    if expected is None:
                        expected = total
                    if total != expected or (not rows and len(seen) < total):
                        raise ValueError('inconsistent query population: ' + query_id)
                    for row in rows:
                        key = (row['secCode'], row['adjunctUrl'])
                        if key in seen:
                            raise ValueError('duplicate across query pages: ' + query_id)
                        seen.add(key)
                        if not qualifies(row['secCode'], row['announcementTitle']):
                            continue
                        match = re.fullmatch(r'finalpage/(\d{4}-\d{2}-\d{2})/(\d+)\.pdf',
                                             row['adjunctUrl'], flags=re.IGNORECASE)
                        if match is None or not start <= match[1] <= end:
                            raise ValueError('selected forecast URL outside requested month')
                        name = f'{row["secCode"]}_{match[1]}_{match[2]}.pdf'
                        if name in notices:
                            raise ValueError('forecast repeated across disjoint monthly scopes')
                        url = 'https://static.cninfo.com.cn/' + row['adjunctUrl']
                        reused = originals.get(name)
                        if reused:
                            raw = reused[0].read_bytes()
                            if hashlib.sha256(raw).hexdigest() != reused[1]['sha256']:
                                raise ValueError('known original changed: ' + name)
                            original_time = reused[1]['acquired_at']
                        else:
                            pdf = requests.get(url, headers=headers, timeout=25)
                            pdf.raise_for_status()
                            raw = pdf.content
                            original_time = datetime.now(timezone.utc).isoformat()
                        if not raw.startswith(b'%PDF-'):
                            raise ValueError('forecast is not a PDF: ' + name)
                        target = output / name
                        target.write_bytes(raw)
                        with pymupdf.open(stream=raw, filetype='pdf') as document:
                            text = '\n'.join(p.get_text() for p in document)
                            pages = len(document)
                        target.with_suffix('.txt').write_text(text, encoding='utf-8')
                        title = row['announcementTitle']
                        notices[name] = dict(code=row['secCode'], title=title, file=name, url=url,
                            publication_date=match[1], publication_timestamp=row.get('announcementTime'),
                            fiscal_period='2021Q1', comparison_period='2020Q1', collection_scope='q1_chain',
                            is_revision=any(term in title for term in ('修正', '更正', '修订', '补充')),
                            acquired_at=original_time, query_observed_at=acquired,
                            reuse_source=str(reused[0]) if reused else None,
                            sha256=hashlib.sha256(raw).hexdigest(), pages=pages, query_matches=[query_id])
                    persist()
                    print(query_id, 'page', page, 'rows', len(rows), 'total', total,
                          'Q1 originals', len(notices), flush=True)
                    if len(seen) >= total:
                        break
                    page += 1
                manifest['completed_queries'].append(dict(query_id=query_id, total=total, unique_rows=len(seen)))
                persist()
        missing = sorted(set(originals) - notices.keys())
        manifest['known_reference_missing'] = missing
        manifest['requested_pages_complete'] = True
        if missing:
            raise ValueError(f'known pilot originals not rediscovered: {len(missing)}')
        manifest['status'] = 'requested_query_pages_and_selected_downloads_complete'
    except Exception as error:
        manifest['failure'] = str(error)
        raise
    finally:
        persist()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--existing', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    collect(args.output, args.existing)


if __name__ == '__main__':
    main()
