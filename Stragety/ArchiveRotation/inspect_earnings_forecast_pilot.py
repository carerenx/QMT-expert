"""Inspect archived forecast literals; never certify a tradable event timeline.

    python -m Stragety.ArchiveRotation.inspect_earnings_forecast_pilot --source output/analysis/archive_rotation/earnings_forecast_pilot_sz --output output/analysis/archive_rotation/earnings_forecast_pilot_sz_tables_precision.json

Read original PDFs after SHA256 verification. Check issuer, explicit 2021Q1
period and agreement of publication date with the Asia/Shanghai date bucket.
Extract only unambiguous attributable-profit percentage-growth ranges;
exclude paragraphs mixing non-recurring-profit scopes. Also inspect explicit
three-column forecast tables, normalize currency and separate loss bases.
Positive-base growth must be compatible with the displayed decimal precision
of both money and percentages. Unsupported/ambiguous layouts remain pending.
Comparison is 2020Q1.
Keep unsupported/ambiguous formats pending. A midnight timestamp is not an
observed release time. First publication and revision coverage remain unknown.
No feature is approved for backtesting; forecasts are not realized earnings.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import unicodedata

import pymupdf

from Stragety.ArchiveRotation.collect_earnings_forecast_pilot import qualifies
from Stragety.ArchiveRotation.collect_earnings_forecast_chain import qualifies as chain_qualifies
from Stragety.ArchiveRotation.forecast_table_terms import attributable_table


def mixed_financial_period_title(title):
    return bool(re.search(r'20\d{2}年?度(?!第?[一1]季度)|20\d{2}年年度|半年度|前三季度|第?[二三四234]季度', title))


def inspect_notice(notice, pages, tables=()):
    text = unicodedata.normalize('NFKC', ''.join(''.join(pages).split()))
    issuer = bool(re.search(r'(?:证券|股票)代码[:：]' + notice['code'], text))
    period = bool(re.search(r'2021年1月1日(?:至|[-—–])(?:2021年)?3月31日', text))
    timestamp = notice.get('publication_timestamp')
    bucket = (datetime.fromtimestamp(timestamp / 1000, timezone(timedelta(hours=8)))
              if timestamp is not None else None)
    date_matches = bucket is not None and bucket.date().isoformat() == notice['publication_date']
    ranges = set()
    forecasts = re.findall(r'(?:预计2021年第一季度|2021年第一季度预计)([^。；;]{0,500})', text)
    for forecast in forecasts:
        for segment in re.findall(r'归属于(?:上市公司|母公司)股东的?净利润([^。；;]{0,500})', forecast):
            if '扣除' in segment or '扣非' in segment or '非经常性损益' in segment:
                continue
            number = r'(\d+(?:,\d{3})*(?:\.\d+)?)'
            pattern = (r'(?:同比(?:增加|增长|上升)|比上年同期(?:增加|增长|上升))(?:约)?' + number
                       + r'%(?:至|到|[-—–~])' + number + '%')
            for low, high in re.findall(pattern, segment):
                bounds = (Decimal(low.replace(',', '')), Decimal(high.replace(',', '')))
                if 0 <= bounds[0] <= bounds[1]:
                    ranges.add(bounds)
    checks = dict(issuer_matches=issuer, explicit_period_matches=period,
                  publication_date_bucket_matches=date_matches,
                  title_in_pilot_scope=(chain_qualifies if notice.get('collection_scope') == 'q1_chain'
                                        else qualifies)(notice['code'], notice['title']),
                  single_financial_period_title=not mixed_financial_period_title(notice['title']))
    verified = all(checks.values()) and len(ranges) == 1
    growth = next(iter(ranges)) if verified else None
    table_terms = []
    for table in tables:
        if not checks['single_financial_period_title']:
            break
        terms = attributable_table(table['rows'])
        if terms is not None:
            table_terms.append(dict(page=table['page'], table=table['table'], terms=terms))
    keys = ('current_profit_low_yuan', 'current_profit_high_yuan', 'previous_profit_yuan',
            'literal_growth_low_pct', 'literal_growth_high_pct')
    fingerprints = {tuple(Decimal(item['terms'][key]) if item['terms'][key] is not None else None
                          for key in keys) for item in table_terms}
    amount_verified = all(checks.values()) and len(fingerprints) == 1
    table_growth_verified = bool(amount_verified and all(
        item['terms']['positive_base_growth_verified'] for item in table_terms))
    return dict(code=notice['code'], source_file=notice['file'], source_sha256=notice['sha256'],
                publication_date=notice['publication_date'], fiscal_period='2021Q1', comparison_period='2020Q1',
                is_revision=notice['is_revision'], checks=checks, distinct_attributable_growth_ranges=len(ranges),
                literal_growth_fields_verified=verified,
                attributable_profit_growth_low_pct=str(growth[0]) if growth else None,
                attributable_profit_growth_high_pct=str(growth[1]) if growth else None,
                table_terms=table_terms, distinct_table_terms=len(fingerprints),
                table_amount_fields_verified=amount_verified,
                table_positive_base_growth_verified=table_growth_verified,
                timestamp_is_midnight_bucket=bool(bucket and bucket.hour == bucket.minute == bucket.second == 0),
                actual_release_time_verified=False, first_publication_verified=False,
                revision_timeline_complete=False, eligible_for_backtest=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest_path = args.source / 'collection_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    records = []
    for notice in manifest['notices']:
        original = args.source / notice['file']
        raw = original.read_bytes()
        if hashlib.sha256(raw).hexdigest() != notice['sha256']:
            raise ValueError('forecast original changed: ' + notice['file'])
        with pymupdf.open(stream=raw, filetype='pdf') as document:
            pages = [page.get_text() for page in document]
            tables = ([] if mixed_financial_period_title(notice['title']) else
                      [dict(page=page.number + 1, table=number + 1, rows=table.extract())
                       for page in document for number, table in enumerate(page.find_tables().tables)])
        records.append(inspect_notice(notice, pages, tables))
    summary = dict(notices=len(records), original_pdf_hashes_verified=len(records),
                   metadata_checks_passed=sum(all(r['checks'].values()) for r in records),
                   literal_growth_fields_verified=sum(r['literal_growth_fields_verified'] for r in records),
                   table_amount_fields_verified=sum(r['table_amount_fields_verified'] for r in records),
                   table_positive_base_growth_verified=sum(r['table_positive_base_growth_verified'] for r in records),
                   mixed_period_documents_pending=sum(not r['checks']['single_financial_period_title'] for r in records),
                   midnight_date_buckets=sum(r['timestamp_is_midnight_bucket'] for r in records),
                   revisions=sum(r['is_revision'] for r in records),
                   collection_status=manifest['status'], coverage_complete=False,
                   original_disclosure_timeline_verified=False, after_tax_performance_verified=False)
    report = dict(summary=summary, records=records, pymupdf_version=version('PyMuPDF'), source_sha256={
        str(path): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in (Path(__file__), Path(__file__).with_name('forecast_table_terms.py'),
                     Path(__file__).with_name('collect_earnings_forecast_chain.py'),
                     Path(__file__).with_name('collect_earnings_forecast_pilot.py'), manifest_path)})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main()
