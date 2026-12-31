"""Build auditable event candidates; do not promote them to settlement records.

    python -m Stragety.ArchiveRotation.parse_distribution_candidates --notices output/analysis/archive_rotation/distribution_notices output/analysis/archive_rotation/distribution_notices_wide --reference output/analysis/archive_rotation/daily_reference --held-audit output/analysis/archive_rotation/v13/weight_equal_held_distributions.json --output output/analysis/archive_rotation/distribution_candidates.json

Read original PDFs only after SHA256 checks. Extract explicit standard table
terms and dates, cross-check with post-2020 daily references, and keep failed
or ambiguous documents pending. Hand-reviewed records remain a separate
category. Neither candidate coverage nor reference agreement settles cash,
shares or taxes. See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pandas as pd
import pymupdf

from Stragety.ArchiveRotation.collect_distribution_notices import implementation_title
from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference
from Stragety.ArchiveRotation.verify_distribution_notices import named_cash_terms, normalized_notice_text, published_reference_cash, star_cash_terms, verify_terms


def standard_candidate(notice, pages):
    first = unicodedata.normalize('NFKC', ''.join(pages[0].split()))
    full = normalized_notice_text(pages)
    days = [int(f'{year}{int(month):02}{int(day):02}') for year, month, day
            in re.findall(r'(\d{4})/(\d{1,2})/(\d{1,2})', pages[0])]
    if notice['code'].startswith(('00', '300', '301')) and len(days) < 3:
        source_days = []
        for label in ('股权登记日(?:为)?[:：]?', r'(?:(?:除权)?除息日|除权日\(除息日\))(?:为)?[:：]?', '(?:现金红利|股息)(?:将)?于'):
            match = re.search(label + r'(\d{4})年(\d{1,2})月(\d{1,2})日', full)
            if match is None:
                raise ValueError('no supported named cash date')
            source_days.append(int(f'{match[1]}{int(match[2]):02}{int(match[3]):02}'))
        announcement = int(notice['announcement_date'].replace('-', ''))
        validate_days([announcement, *source_days])
        if not announcement <= source_days[0] < source_days[1] <= source_days[2] <= 20251231:
            raise ValueError('dates outside the supported timeline')
        cash = named_cash_terms(full)
        event = dict(code='sz' + notice['code'], source_format='sz_cash_named', announcement_day=announcement,
                     record_day=source_days[0], ex_day=source_days[1], share_listing_day=None,
                     cash_payment_day=source_days[2], gross_cash_per_share=cash,
                     capital_transfer_per_share=0, source_url=notice['url'], source_file=notice['file'], sha256=notice['sha256'])
        verify_terms(event, pages)
        return event
    if len(days) < 3:
        raise ValueError('no supported standard date table')
    validate_days(days)
    cash = re.search(r'A股每股现金红利(?:人民币)?([\d.]+)', first)
    star_cash = star_cash_terms(first) if cash is None and notice['code'].startswith('688') else None
    shares = re.search(r'每股转增(?:股份)?([\d.]+)股?', first)
    if (cash is None and star_cash is None) or (shares is not None and len(days) < 4):
        raise ValueError('no supported per-share terms')
    record, ex = days[:2]
    listing = days[2] if shares else None
    payment = days[3] if shares else days[2]
    announcement = int(notice['announcement_date'].replace('-', ''))
    validate_days([announcement, record, ex, payment])
    if not announcement <= record < ex <= payment or (listing is not None and listing < ex) or max(days) > 20251231:
        raise ValueError('dates outside the supported timeline')
    event = dict(code=('sh' if notice['code'].startswith(('60', '688')) else 'sz') + notice['code'],
                 announcement_day=announcement, record_day=record, ex_day=ex,
                 share_listing_day=listing, cash_payment_day=payment,
                 gross_cash_per_share=float(cash[1]) if cash else star_cash,
                 capital_transfer_per_share=float(shares[1]) if shares else 0,
                 source_url=notice['url'], source_file=notice['file'], sha256=notice['sha256'])
    if cash is None:
        event['source_format'] = 'star_per_share'
    if '差异化分红送转:是' in first:
        virtual = published_reference_cash(full)
        if virtual is None or shares is not None:
            raise ValueError('differential terms need individual review')
        event['reference_cash_per_share'] = virtual
    verify_terms(event, pages)
    return event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--notices', type=Path, nargs='+', required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--held-audit', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--end-year', type=int, choices=range(2020, 2026), default=2025)
    args = parser.parse_args()
    archive = {}
    identical_duplicates = []
    for directory in args.notices:
        for manifest in sorted(directory.glob('*_manifest.json')):
            for notice in json.loads(manifest.read_text(encoding='utf-8')):
                if implementation_title(notice['title']):
                    if notice['file'] in archive:
                        if (archive[notice['file']][1]['sha256'] != notice['sha256'] or
                                hashlib.sha256((directory / notice['file']).read_bytes()).hexdigest() != notice['sha256']):
                            raise ValueError('conflicting duplicate source document')
                        identical_duplicates.append(dict(file=notice['file'], duplicate_archive=str(directory)))
                        continue
                    archive[notice['file']] = (directory, notice)
    reviewed = json.loads(Path(__file__).with_name('verified_distribution_notices.json').read_text(encoding='utf-8'))['events']
    reviewed_by_file = {event['source_file']: event for event in reviewed}
    references = read_reference(args.reference, range(2020, args.end_year + 1)).sort_values(['code', 'day'])
    references['prior_close'] = references.groupby('code').daily_ref_close.shift()
    references = references.set_index(['day', 'code'])
    candidates = []
    pending = []
    for name, (directory, notice) in archive.items():
        raw = (directory / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != notice['sha256']:
            raise ValueError('original source changed: ' + name)
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            pages = [page.get_text() for page in pdf]
        try:
            event = reviewed_by_file.get(name) or standard_candidate(notice, pages)
            if name in reviewed_by_file:
                if event['sha256'] != notice['sha256']:
                    raise ValueError('reviewed source differs from archived original')
                verify_terms(event, pages)
            days = [event[key] for key in ('announcement_day', 'record_day', 'ex_day', 'cash_payment_day')]
            validate_days(days)
            payment_floor = (days[1] if event.get('source_format') == 'sz_cash_pre_ex_notice' else days[2])
            if (event['announcement_day'] != int(notice['announcement_date'].replace('-', ''))
                    or not days[0] <= days[1] < days[2] <= 20251231
                    or not payment_floor <= days[3] <= 20251231
                    or (event['share_listing_day'] is not None and not days[2] <= event['share_listing_day'] <= 20251231)):
                raise ValueError('reviewed/source timeline mismatch')
            reference = references.loc[(event['ex_day'], event['code'])]
            expected = (reference.prior_close - event.get('reference_cash_per_share', event['gross_cash_per_share'])) / (
                1 + event.get('reference_transfer_per_share', event['capital_transfer_per_share']))
            if (not pd.notna(expected) or not pd.notna(reference.execution_preclose)
                    or reference.execution_preclose <= 0 or abs(expected - reference.execution_preclose) > .011):
                raise ValueError('source terms do not match daily reference')
            candidates.append(dict(event, review_status='manual' if name in reviewed_by_file else 'machine_candidate',
                                   observed_reference=float(reference.execution_preclose), theoretical_reference=float(expected)))
        except (ValueError, KeyError) as error:
            pending.append(dict(file=name, reason=str(error)))
    held = json.loads(args.held_audit.read_text(encoding='utf-8'))
    coverage = []
    for split in held:
        for item in split['events']:
            matched = [event for event in candidates if (event['code'], event['ex_day']) == (item['code'], item['day'])]
            status = ('ambiguous' if len(matched) > 1 else
                      'manual' if any(event['review_status'] == 'manual' for event in matched) else
                      'machine_candidate' if matched else 'unmatched')
            coverage.append(dict(day=item['day'], code=item['code'], status=status,
                                 source_files=[event['source_file'] for event in matched]))
    result = dict(coverage_complete=False, settlement_applied=False, candidates=candidates,
                  pending_documents=pending, identical_duplicates=identical_duplicates, held_reference_changes=coverage)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(documents=len(archive), candidates=len(candidates), pending=len(pending),
                          held_status_counts={status: sum(row['status'] == status for row in coverage)
                                              for status in ('manual', 'machine_candidate', 'ambiguous', 'unmatched')})))


if __name__ == '__main__':
    main()
