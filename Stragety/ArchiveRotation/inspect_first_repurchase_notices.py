"""Check original first-execution paragraphs and archived query integrity.

    output/analysis/archive_rotation/ml_env/Scripts/python.exe -m Stragety.ArchiveRotation.inspect_first_repurchase_notices --notices output/analysis/archive_rotation/first_repurchase_2021_2022 --output output/analysis/archive_rotation/first_repurchase_inspection.json

Rehash originals and raw queries. Accept only a unique dated sentence with
explicit first execution, positive executed shares/cash, no proposal terms,
and consistent issuer/publication bucket. Unresolved text stays pending.
No price signal, company cancellation assumption, broker cash entitlement
or complete historical-disclosure claim is made. Only2020+ actual dates.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

import pymupdf

from Stragety.ArchiveRotation.collect_first_repurchase_notices import qualifies, query_periods
from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.forecast_table_terms import NUMBER, UNITS, normalized


def execution_terms(pages):
    full = normalized(''.join(pages))
    candidates = {}
    pattern = r'(\d{4})年(\d{1,2})月(\d{1,2})日([^。]{0,700}首次[^。]{0,700})。'
    for match in re.finditer(pattern, full):
        sentence = match[0]
        prefix = full[max(0, match.start() - 8):match.start()]
        if (prefix.endswith('截至') or re.search(r'(?:将于|计划于|拟于)$', prefix)
                or len(set(re.findall(r'\d{4}年\d{1,2}月\d{1,2}日', sentence))) != 1
                or re.search(r'将|计划', sentence.split('首次')[0])):
            continue
        if re.search(r'拟|预计|审议通过|董事会|股东大会|不超过|不低于|港元|美元', sentence):
            continue
        if re.search(r'[HB]股', full) and 'A股' not in sentence:
            continue
        shares = {Decimal(value.replace(',', '')) for value in re.findall(
            r'回购(?:公司)?(?:A股)?(?:股份|股票)(?:数量)?(?:为)?(' + NUMBER + r')股', sentence)}
        cash = {Decimal(value.replace(',', '')) * UNITS[unit] for value, unit in re.findall(
            r'(?:支付(?:的)?(?:总)?金额|支付的资金总额|交易总金额|成交(?:总)?金额|成交总额)(?:为)?(?:人民币)?(' + NUMBER + r')(亿元|万元|元)', sentence)}
        if len(shares) != 1 or len(cash) != 1:
            continue
        quantity = shares.pop()
        amount = cash.pop()
        if quantity <= 0 or quantity != quantity.to_integral_value() or amount <= 0:
            continue
        day = int(datetime(int(match[1]), int(match[2]), int(match[3])).strftime('%Y%m%d'))
        validate_days([day])
        candidates[day, int(quantity), amount] = sentence
    if len(candidates) != 1:
        raise ValueError('no unique explicit positive first-execution sentence')
    (day, shares, cash), sentence = next(iter(candidates.items()))
    return dict(actual_execution_day=day, executed_shares=shares, executed_cash_yuan=str(cash),
                literal_execution_sentence=sentence, share_cancellation_verified=False)


def inspect(directory):
    manifest_path = directory / 'collection_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if manifest['status'] != 'requested_query_pages_and_selected_downloads_complete':
        raise ValueError('source collection is incomplete')
    if hashlib.sha256((directory / 'collector_source_snapshot.py').read_bytes()).hexdigest() != manifest['collector_sha256']:
        raise ValueError('collector snapshot hash differs')
    scopes = {}
    selected = {}
    for query in manifest['queries']:
        raw = (directory / query['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != query['sha256']:
            raise ValueError('query source hash differs')
        data = json.loads(raw)
        params = query['params']
        if (params['searchkey'] != '首次回购' or params.get('category') or params['stock']
                or params['column'] != ('sse' if params['plate'] == 'sh' else 'szse')):
            raise ValueError('query differs from declared scope')
        start, end = params['seDate'].split('~')
        if (start, end) not in query_periods():
            raise ValueError('query outside permitted monthly scopes')
        key = (params['plate'], start)
        group = scopes.setdefault(key, dict(total=data['totalAnnouncement'], pages=[], rows=set()))
        if group['total'] != data['totalAnnouncement'] or query['total'] != group['total']:
            raise ValueError('query population changed')
        group['pages'].append(params['pageNum'])
        rows = data.get('announcements') or []
        if len(rows) != query['rows']:
            raise ValueError('query row count differs')
        for row in rows:
            identity = (row['secCode'], row['adjunctUrl'])
            if identity in group['rows']:
                raise ValueError('duplicate query row')
            group['rows'].add(identity)
            if qualifies(row['secCode'], row['announcementTitle']):
                url = row['adjunctUrl']
                match = re.fullmatch(r'finalpage/(\d{4}-\d{2}-\d{2})/(\d+)\.pdf', url, re.I)
                if match is None or not start <= match[1] <= end:
                    raise ValueError('selected URL/date differs')
                name = f'{row["secCode"]}_{match[1]}_{match[2]}.pdf'
                if name in selected:
                    raise ValueError('selected source duplicates across scopes')
                selected[name] = row
    expected = {(board, start) for board in ('sh', 'sz') for start, _ in query_periods()}
    if scopes.keys() != expected:
        raise ValueError('missing monthly query scope')
    for group in scopes.values():
        if len(group['rows']) != group['total'] or sorted(group['pages']) != list(range(1, len(group['pages']) + 1)):
            raise ValueError('query pages incomplete')
    archived = {notice['file']: notice for notice in manifest['notices']}
    if len(archived) != len(manifest['notices']) or archived.keys() != selected.keys():
        raise ValueError('selected query titles and archived originals disagree')
    records = []
    for name, notice in archived.items():
        raw = (directory / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != notice['sha256']:
            raise ValueError('original PDF hash differs')
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            pages = [page.get_text() for page in pdf]
        first = normalized(pages[0])
        timestamp = notice.get('publication_timestamp')
        bucket = (datetime.fromtimestamp(timestamp / 1000, timezone(timedelta(hours=8))).strftime('%Y-%m-%d')
                  if timestamp is not None else None)
        checks = dict(issuer_matches=bool(re.search(r'(?:证券|股票)代码:' + notice['code'], first)),
                      publication_bucket_matches=bucket == notice['publication_date'],
                      not_revision=not notice['is_revision'])
        record = dict(code=notice['code'], source_file=name, source_sha256=notice['sha256'],
                      publication_date=notice['publication_date'], is_revision=notice['is_revision'], checks=checks,
                      source_verified=False)
        try:
            terms = execution_terms(pages)
            published = int(notice['publication_date'].replace('-', ''))
            checks['actual_date_not_after_publication'] = terms['actual_execution_day'] <= published
            record['terms'] = terms
            record['source_verified'] = all(checks.values())
            if not record['source_verified']:
                record['pending_reason'] = 'issuer/date bucket/revision checks failed'
        except ValueError as error:
            record['pending_reason'] = str(error)
        records.append(record)
    summary = dict(monthly_scopes=len(scopes), query_pages=len(manifest['queries']),
                   raw_query_rows=sum(len(group['rows']) for group in scopes.values()),
                   pdf_originals=len(records), source_verified=sum(row['source_verified'] for row in records),
                   pending_reasons=dict(Counter(row.get('pending_reason') for row in records if not row['source_verified'])),
                   requested_source_integrity_checks_passed=True, entire_disclosure_history_verified=False,
                   actual_publication_time_verified=False, strategy_performance_verified=False)
    return dict(summary=summary, records=records,
                source_sha256={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in
                               (Path(__file__), manifest_path, Path(__file__).with_name('forecast_table_terms.py'),
                                Path(__file__).with_name('collect_first_repurchase_notices.py'),
                                Path(__file__).with_name('date_scope.py'))})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--notices', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('preserve prior output')
    result = inspect(args.notices)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result['summary']))
