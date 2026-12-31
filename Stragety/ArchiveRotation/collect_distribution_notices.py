"""Archive public issuer implementation notices, without trading/data RPCs.

    python -m Stragety.ArchiveRotation.collect_distribution_notices --codes 605500 605298 --output output/analysis/archive_rotation/distribution_notices

Only announcement dates from 2020 through 2025 are requested/accepted.
Archive raw responses and implementation-title PDFs, SHA256 and acquisition time. Text is
for review, not automatically trusted as normalized settlement events.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import pymupdf
import requests


def implementation_title(title):
    return bool(re.search(r'(?:权益分[派配]|利润分配|分红派息).*实施(?:的)?公告$', title.strip()))


def collect(code, output, keyword='权益分派实施', end_date='2025-12-31'):
    if not re.fullmatch(r'(?:(?:60|00)\d{4}|688\d{3}|30[01]\d{3})', code):
        raise ValueError('expected a supported A-share code')
    datetime.strptime(end_date, '%Y-%m-%d')
    if not '2020-01-01' <= end_date <= '2025-12-31':
        raise ValueError('announcement range must stay within 2020-2025')
    shanghai = code.startswith(('60', '688'))
    headers = {'Referer': 'https://www.cninfo.com.cn/', 'User-Agent': 'Mozilla/5.0'}
    response = requests.post('https://www.cninfo.com.cn/new/information/topSearch/query',
                             data={'keyWord': code, 'maxNum': 10}, headers=headers, timeout=25)
    response.raise_for_status()
    lookup = response.json()
    issuer, = [row for row in lookup if row['code'] == code]
    output.mkdir(parents=True, exist_ok=True)
    (output / f'{code}_lookup.json').write_bytes(response.content)
    (output / f'{code}_query_scope.json').write_text(json.dumps(dict(
        code=code, start='2020-01-01', end=end_date, keyword=keyword,
        plate='sh' if shanghai else 'sz', acquired_at=datetime.now(timezone.utc).isoformat()), indent=2), encoding='utf-8')
    notices = []
    page = 1
    seen = set()
    while True:
        response = requests.post('https://www.cninfo.com.cn/new/hisAnnouncement/query',
            data={'pageNum': page, 'pageSize': 30, 'column': 'sse' if shanghai else 'szse',
                  'tabName': 'fulltext', 'plate': 'sh' if shanghai else 'sz',
                  'stock': f'{code},{issuer["orgId"]}', 'searchkey': keyword,
                  'seDate': '2020-01-01~' + end_date, 'isHLtitle': 'false'},
            headers=headers, timeout=25)
        response.raise_for_status()
        (output / f'{code}_query_{page}.json').write_bytes(response.content)
        data = response.json()
        rows = data.get('announcements') or []
        if not rows and len(seen) < data['totalAnnouncement']:
            raise ValueError('announcement query returned incomplete results')
        for row in rows:
            match = re.fullmatch(r'finalpage/(\d{4}-\d{2}-\d{2})/(\d+)\.pdf', row['adjunctUrl'], flags=re.IGNORECASE)
            if row['secCode'] != code or match is None or not '2020-01-01' <= match[1] <= end_date:
                raise ValueError('announcement outside requested security/date scope')
            if match[2] in seen:
                raise ValueError('duplicate announcement across query pages')
            seen.add(match[2])
            if not implementation_title(row['announcementTitle']):
                continue
            url = 'https://static.cninfo.com.cn/' + row['adjunctUrl']
            path = output / f'{code}_{match[1]}_{match[2]}.pdf'
            pdf = requests.get(url, headers=headers, timeout=25)
            pdf.raise_for_status()
            if not pdf.content.startswith(b'%PDF-'):
                raise ValueError('announcement download is not PDF')
            path.write_bytes(pdf.content)
            with pymupdf.open(path) as document:
                text = '\n'.join(page.get_text() for page in document)
                pages = len(document)
            path.with_suffix('.txt').write_text(text, encoding='utf-8')
            notices.append(dict(code=code, announcement_date=match[1], title=row['announcementTitle'],
                                is_implementation_notice=implementation_title(row['announcementTitle']),
                                url=url, file=path.name, sha256=hashlib.sha256(pdf.content).hexdigest(),
                                pages=pages, acquired_at=datetime.now(timezone.utc).isoformat()))
        if len(seen) >= data['totalAnnouncement']:
            break
        page += 1
    (output / f'{code}_manifest.json').write_text(json.dumps(notices, ensure_ascii=False, indent=2), encoding='utf-8')
    print(code, len(seen), 'query matches;', len(notices), 'implementation PDFs archived', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codes', nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--keyword', default='权益分派实施')
    args = parser.parse_args()
    for code in args.codes:
        collect(code, args.output, args.keyword)


if __name__ == '__main__':
    main()
