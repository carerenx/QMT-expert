"""Archive a fixed public-forecast pilot; no signal fitting or trading.

    python -m Stragety.ArchiveRotation.collect_earnings_forecast_pilot --output output/analysis/archive_rotation/earnings_forecast_pilot_collected
    python -m Stragety.ArchiveRotation.collect_earnings_forecast_pilot --query sz_forecast --output output/analysis/archive_rotation/earnings_forecast_pilot_sz

Query both exchanges for forecast/increase titles disclosed 2021-04-01 to
2021-04-15. Keep main-board 2021 Q1 forecasts, including corrections, with
original response/PDF hashes and acquisition timestamps. Fiscal comparison
base is 2020 Q1; no pre-2020 financial observations are selected as features.
The pilot does not prove a complete forecast timeline, first publication,
availability before an intraday order, financial accuracy or return alpha.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import pymupdf
import requests


START = '2021-04-01'
END = '2021-04-15'


def qualifies(code, title):
    return bool(re.fullmatch(r'(?:60|00)\d{4}', code)
                and re.search(r'2021(?:年(?:度)?)?第?[一1]季度', title)
                and ('业绩预告' in title or '业绩预增' in title) and '说明会' not in title)


def collect(output, selected_queries=None):
    output.mkdir(parents=True, exist_ok=True)
    headers = {'Referer': 'https://www.cninfo.com.cn/', 'User-Agent': 'Mozilla/5.0'}
    notices = {}
    queries = []
    manifest = dict(status='incomplete', start=START, end=END, fiscal_period='2021Q1',
                    comparison_period='2020Q1', requested_queries=selected_queries or [
                        'sh_forecast', 'sh_increase', 'sz_forecast', 'sz_increase'],
                    coverage_complete=False, notices=[], queries=queries)
    path = output / 'collection_manifest.json'
    try:
        for board, column in (('sh', 'sse'), ('sz', 'szse')):
            for kind, keyword in (('forecast', '业绩预告'), ('increase', '业绩预增')):
                if selected_queries is not None and f'{board}_{kind}' not in selected_queries:
                    continue
                page = 1
                seen = set()
                expected = None
                while True:
                    params = dict(pageNum=page, pageSize=30, column=column, tabName='fulltext',
                                  plate=board, stock='', searchkey=keyword, seDate=f'{START}~{END}', isHLtitle='false')
                    response = requests.post('https://www.cninfo.com.cn/new/hisAnnouncement/query',
                                             data=params, headers=headers, timeout=25)
                    response.raise_for_status()
                    raw_path = output / f'{board}_{kind}_query_{page}.json'
                    raw_path.write_bytes(response.content)
                    acquired = datetime.now(timezone.utc).isoformat()
                    data = response.json()
                    total = data['totalAnnouncement']
                    rows = data.get('announcements') or []
                    queries.append(dict(file=raw_path.name, params=params, total=total, rows=len(rows),
                                        expected_population=expected,
                                        sha256=hashlib.sha256(response.content).hexdigest(), acquired_at=acquired))
                    if expected is None:
                        expected = total
                    if total != expected:
                        raise ValueError('query population changed during pagination')
                    if not rows and len(seen) < total:
                        raise ValueError('empty page before the reported query population is exhausted')
                    for row in rows:
                        key = (row['secCode'], row['adjunctUrl'])
                        if key in seen:
                            raise ValueError('duplicate announcement across query pages')
                        seen.add(key)
                        if not qualifies(row['secCode'], row['announcementTitle']):
                            continue
                        match = re.fullmatch(r'finalpage/(\d{4}-\d{2}-\d{2})/(\d+)\.pdf',
                                             row['adjunctUrl'], flags=re.IGNORECASE)
                        if match is None or not START <= match[1] <= END:
                            raise ValueError('selected forecast URL outside the pilot date scope')
                        name = f'{row["secCode"]}_{match[1]}_{match[2]}.pdf'
                        query_name = f'{board}_{kind}'
                        if name in notices:
                            notices[name]['query_matches'].append(query_name)
                            continue
                        url = 'https://static.cninfo.com.cn/' + row['adjunctUrl']
                        pdf = requests.get(url, headers=headers, timeout=25)
                        pdf.raise_for_status()
                        if not pdf.content.startswith(b'%PDF-'):
                            raise ValueError('forecast download is not a PDF')
                        target = output / name
                        target.write_bytes(pdf.content)
                        with pymupdf.open(target) as document:
                            text = '\n'.join(page.get_text() for page in document)
                            pages = len(document)
                        target.with_suffix('.txt').write_text(text, encoding='utf-8')
                        title = row['announcementTitle']
                        notices[name] = dict(code=row['secCode'], title=title, publication_date=match[1],
                            publication_timestamp=row.get('announcementTime'), fiscal_period='2021Q1',
                            comparison_period='2020Q1', is_revision=any(term in title for term in ('修正', '更正', '修订')),
                            file=name, url=url, sha256=hashlib.sha256(pdf.content).hexdigest(), pages=pages,
                            acquired_at=datetime.now(timezone.utc).isoformat(), query_matches=[query_name])
                    manifest['notices'] = list(notices.values())
                    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
                    print(board, kind, 'page', page, 'rows', len(rows), 'total', total,
                          'archived forecasts', len(notices), flush=True)
                    if len(seen) >= total:
                        break
                    page += 1
        manifest['status'] = 'requested_query_pages_and_selected_downloads_complete'
    except Exception as error:
        manifest['failure'] = str(error)
        raise
    finally:
        manifest['notices'] = list(notices.values())
        path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--query', choices=('sh_forecast', 'sh_increase', 'sz_forecast', 'sz_increase'), nargs='+')
    args = parser.parse_args()
    collect(args.output, args.query)


if __name__ == '__main__':
    main()
