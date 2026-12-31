"""Archive SSE yearbooks and extract2020-2022 IPO identity/listing metadata.

    python -m Stragety.ArchiveRotation.prepare_sse_ipo_calendar --output output/analysis/archive_rotation/early_listing_sources

Only code, name and in-scope listing date are normalized. IPO membership
comes from annual initial-offering tables, dates from A-share new listings.
Do not treat relistings/merger listings as IPOs or ingest financial/price
columns. Header-only scanning locates relevant tables; no pre2020 quotes
are used. See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

import pymupdf
import requests


URLS = {
    2020: 'https://www.sse.com.cn/aboutus/publication/yearly/documents/c/10061073/files/3434d1799d1145dc826c16c34bd097bf.pdf',
    2021: 'https://www.sse.com.cn/aboutus/publication/yearly/documents/c/10061072/files/dfca40e586304401b1f7a55c22684bc5.pdf',
    2022: 'https://www.sse.com.cn/aboutus/publication/yearly/documents/c/10791349/files/85c1e61617f44332ac2f04dbbe5cd530.pdf',
}


def extract_tables(document, year):
    if year not in URLS:
        raise ValueError('only2020-2022 metadata supported')
    ipo = {}
    listings = {}
    pages = dict(ipo=[], listing=[])
    for index, page in enumerate(document):
        header = ''.join(page.get_text(clip=pymupdf.Rect(0, 0, page.rect.width, 115)).split())
        initial = '股票年度首次发行' in header
        changes = '上市公司股份变动' in header
        if not (initial or changes):
            continue
        text = page.get_text()
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if initial and '证券代码' in text:
            pages['ipo'].append(index + 1)
            for offset, line in enumerate(lines):
                if re.fullmatch(r'(?:60|68)\d{4}', line):
                    if line in ipo:
                        raise ValueError('duplicate annual IPO code')
                    ipo[line] = dict(name=lines[offset + 1], ipo_source_page=index + 1)
        if changes:
            pages['listing'].append(index + 1)
            # Each row explicitly names the change reason. A random reference
            # date, offer date or first observed price cannot supply this field.
            pattern = r'(?m)^(\d{6})\n([^\n]+)\n[0-9., ]+\nA *股新上市\n(\d{4})\. *(\d{2})\. *(\d{2})'
            for match in re.finditer(pattern, '\n'.join(lines)):
                day = int(match[3] + match[4] + match[5])
                if day // 10000 != year:
                    raise ValueError('listing date outside declared annual scope')
                if match[1] in listings:
                    raise ValueError('duplicate new-listing date')
                listings[match[1]] = dict(listing_day=day, listing_source_page=index + 1)
    if not ipo or not listings or set(ipo) - set(listings):
        raise ValueError(f'{year}: incomplete IPO/listing table linkage, missing {sorted(set(ipo) - set(listings))[:8]}')
    records = [dict(code='sh' + code, **ipo[code], **listings[code]) for code in sorted(ipo) if code.startswith('60')]
    excluded = [dict(code='sh' + code, **listings[code], reason='new_listing_not_in_annual_IPO_table')
                for code in sorted(set(listings) - set(ipo))]
    return records, dict(year=year, annual_ipo_codes=len(ipo), new_A_listing_codes=len(listings),
                         main_board_ipo_codes=len(records), source_pages=pages, excluded_new_listings=excluded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result_path = args.output / 'sse_ipo_calendar.json'
    if result_path.exists():
        parser.error('preserve prior normalized calendars')
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    audits = []
    sources = [Path(__file__)]
    for year, url in URLS.items():
        path = args.output / f'sse_yearbook_{year + 1}.pdf'
        metadata_path = path.with_name(path.stem + '_manifest.json')
        if path.exists():
            metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
            if metadata['url'] != url or hashlib.sha256(path.read_bytes()).hexdigest() != metadata['sha256']:
                raise ValueError('archived original changed')
        else:
            response = requests.get(url, timeout=40)
            response.raise_for_status()
            if not response.content.startswith(b'%PDF-'):
                raise ValueError('not a PDF source')
            path.write_bytes(response.content)
            metadata = dict(url=url, sha256=hashlib.sha256(response.content).hexdigest(),
                            acquired_at=datetime.now(timezone.utc).isoformat(), metadata_year=year)
            metadata_path.write_text(json.dumps(metadata, indent=2), encoding='utf-8')
        with pymupdf.open(path) as document:
            rows, audit = extract_tables(document, year)
        records.extend(rows)
        audits.append(audit)
        sources += [path, metadata_path]
        print(json.dumps(audit, ensure_ascii=True), flush=True)
    if len({row['code'] for row in records}) != len(records):
        raise ValueError('issuer appears as an IPO in multiple years')
    result = dict(records=records, audits=audits, original_metadata_only=True, stock_price_fields_used=False,
                  source_sha256={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sources})
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
