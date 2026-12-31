"""Archive public first-repurchase titles; not approved trading signals.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.collect_first_repurchase_notices --output output/analysis/archive_rotation/first_repurchase_2021_2022

Query each exchange in disjoint2021-2022 monthly windows, keyword首次回购,
no category restriction. Keep main-board first-repurchase titles, including
corrections; exclude explicit H/B-only titles and incentive cancellation.
Persist every response, requested params, acquisition time and SHA; then
download selected originals with their date buckets and issuer metadata.
Title matching alone does NOT establish an actual execution or complete
first-ever history. Original text verification and conservative availability
are separate. No pre2020 data, paid sources, Redis or trading APIs.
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


def qualifies(code, title):
    return bool(re.fullmatch(r'(?:60|00)\d{4}', code)
                and re.search(r'首次.*回购.*公告$', title.strip())
                and not re.search(r'限制性|注销|提议|报告书|回购方案', title)
                and not (re.search(r'[HB]股', title) and 'A股' not in title))


def query_periods():
    return [(f'{year}-{month:02}-01', f'{year}-{month:02}-{monthrange(year, month)[1]:02}')
            for year in (2021, 2022) for month in range(1, 13)]


def collect(output):
    if output.exists():
        raise ValueError('preserve prior collections; use a fresh output directory')
    output.mkdir(parents=True)
    source = Path(__file__).read_bytes()
    (output / 'collector_source_snapshot.py').write_bytes(source)
    headers = {'Referer': 'https://www.cninfo.com.cn/', 'User-Agent': 'Mozilla/5.0'}
    manifest = dict(status='incomplete', start='2021-01-01', end='2022-12-31', keyword='首次回购',
                    queries=[], completed_queries=[], notices=[], coverage_complete=False,
                    collector_sha256=hashlib.sha256(source).hexdigest())
    manifest_path = output / 'collection_manifest.json'
    selected = {}

    def persist():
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
                    params = dict(pageNum=page, pageSize=30, column=column, plate=board, tabName='fulltext',
                                  stock='', searchkey='首次回购', seDate=f'{start}~{end}', isHLtitle='false')
                    response = requests.post('https://www.cninfo.com.cn/new/hisAnnouncement/query',
                                             data=params, headers=headers, timeout=25)
                    response.raise_for_status()
                    acquired = datetime.now(timezone.utc).isoformat()
                    path = output / f'{query_id}_query_{page}.json'
                    path.write_bytes(response.content)
                    data = response.json()
                    rows = data.get('announcements') or []
                    total = data['totalAnnouncement']
                    manifest['queries'].append(dict(file=path.name, params=params, rows=len(rows), total=total,
                        acquired_at=acquired, sha256=hashlib.sha256(response.content).hexdigest()))
                    if expected is None:
                        expected = total
                    if total != expected or (not rows and len(seen) < total):
                        raise ValueError('inconsistent query population: ' + query_id)
                    for row in rows:
                        key = (row['secCode'], row['adjunctUrl'])
                        if key in seen:
                            raise ValueError('duplicate across pages: ' + query_id)
                        seen.add(key)
                        if not qualifies(row['secCode'], row['announcementTitle']):
                            continue
                        code = row['secCode']
                        if not code.startswith('60' if board == 'sh' else '00'):
                            raise ValueError('selected issuer differs from requested exchange')
                        match = re.fullmatch(r'finalpage/(\d{4}-\d{2}-\d{2})/(\d+)\.pdf', row['adjunctUrl'], re.I)
                        if match is None or not start <= match[1] <= end:
                            raise ValueError('selected publication outside monthly scope')
                        name = f'{code}_{match[1]}_{match[2]}.pdf'
                        if name in selected:
                            raise ValueError('selected document repeats across disjoint scopes')
                        title = row['announcementTitle']
                        selected[name] = dict(code=code, title=title, file=name,
                            url='https://static.cninfo.com.cn/' + row['adjunctUrl'],
                            publication_date=match[1], publication_timestamp=row.get('announcementTime'),
                            is_revision=any(term in title for term in ('更正', '修正', '修订', '补充')),
                            query_id=query_id, query_observed_at=acquired)
                    manifest['selected_metadata'] = list(selected.values())
                    persist()
                    print(query_id, 'page', page, 'total', total, 'selected', len(selected), flush=True)
                    if len(seen) >= total:
                        break
                    page += 1
                manifest['completed_queries'].append(dict(query_id=query_id, total=total, unique_rows=len(seen)))
                persist()
        manifest['requested_query_pages_complete'] = True
        for notice in selected.values():
            response = requests.get(notice['url'], headers=headers, timeout=25)
            response.raise_for_status()
            raw = response.content
            if not raw.startswith(b'%PDF-'):
                raise ValueError('selected original is not PDF: ' + notice['file'])
            target = output / notice['file']
            target.write_bytes(raw)
            with pymupdf.open(stream=raw, filetype='pdf') as pdf:
                pages = len(pdf)
                content = '\n'.join(page.get_text() for page in pdf)
            target.with_suffix('.txt').write_text(content, encoding='utf-8')
            manifest['notices'].append(dict(notice, pages=pages, sha256=hashlib.sha256(raw).hexdigest(),
                                            acquired_at=datetime.now(timezone.utc).isoformat()))
            persist()
            if len(manifest['notices']) % 50 == 0:
                print('original PDFs', len(manifest['notices']), '/', len(selected), flush=True)
        known = {'000338_2022-05-25_1213481606.pdf', '002352_2022-03-04_1212503087.pdf',
                 '002414_2022-09-21_1214635737.pdf'}
        manifest['known_reference_missing'] = sorted(known - selected.keys())
        if manifest['known_reference_missing']:
            raise ValueError('known primary first-execution titles not rediscovered')
        manifest['status'] = 'requested_query_pages_and_selected_downloads_complete'
    except Exception as error:
        manifest['failure'] = str(error)
        raise
    finally:
        persist()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    collect(parser.parse_args().output)
