"""Verify reviewed notices against original PDFs and post-2020 references.

    python -m Stragety.ArchiveRotation.verify_distribution_notices --notices output/analysis/archive_rotation/distribution_notices output/analysis/archive_rotation/distribution_notices_traded --reference output/analysis/archive_rotation/daily_reference --orders output/analysis/archive_rotation/v13/continuous_weight_equal_standard_orders.csv --output output/analysis/archive_rotation/verified_cashreview_sources.json

The current source layout is checked literally, not inferred from price gaps.
Actual distribution terms and virtual ex-reference terms remain separate.
Original-account record-date shares are diagnostic snapshots; no account
cash, stock quantity, return or execution history is modified.
"""

import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pandas as pd
import pymupdf

from Stragety.ArchiveRotation.date_scope import validate_days
from Stragety.ArchiveRotation.prepare_daily_reference import read_reference


def normalized_notice_text(pages):
    cleaned = []
    for number, page in enumerate(pages, 1):
        lines = [line.strip() for line in page.splitlines() if line.strip()]
        if lines and lines[0] == str(number):
            lines.pop(0)
        if lines and lines[-1] == str(number):
            lines.pop()
        cleaned.append(''.join(lines))
    full = unicodedata.normalize('NFKC', ''.join(''.join(cleaned).split()))
    # Reviewed page footer in 300321: only restore a year split by this exact text.
    footer = '本公司及董事会全体成员保证信息披露的内容真实、准确、完整,没有虚假记载、误导性陈述或重大遗漏。'
    return re.sub(r'(\d{4})' + re.escape(footer) + r'(?=年\d{1,2}月\d{1,2}日)', r'\1', full)


def published_reference_cash(full):
    amounts = {float(value) for value in re.findall(r'前(?:一交易日)?收盘(?:价格|价)[-−]([\d.]+)', full)}
    if len(amounts) > 1:
        raise ValueError('ambiguous numeric reference formulas')
    if amounts:
        return amounts.pop()
    virtual = re.search(r'虚拟分派的(?:每股)?现金红利.*?(?:=|≈)([\d.]+)元/股', full)
    return float(virtual[1]) if virtual else None


def star_cash_terms(first):
    if ('每股分配比例' not in first or '差异化分红送转:否' not in first
            or 'B股' in first or '存托凭证' in first):
        raise ValueError('unlabelled STAR cash needs an explicit simple per-share table')
    values = {float(value) for value in re.findall(r'每股现金红利(?:人民币)?([\d.]+)元', first)}
    if len(values) != 1:
        raise ValueError('ambiguous STAR per-share cash')
    return values.pop()


def named_cash_terms(full):
    if re.search(r'(?:每10股|每股)(?:送|转增)|回购专用|回购专户|虚拟|差异化分红', full):
        raise ValueError('named distribution needs individual share/reference review')
    amounts = {float(value) for value in re.findall(r'每10股派([\d.]+)元人民币现金', full)}
    amounts.update(float(value) for value in re.findall(r'每10股派现金([\d.]+)元人民币\(含税', full))
    amounts.update(float(value) for value in re.findall(r'每10股([\d.]+)元人民币现金\(含税', full))
    current = re.search(r'二[、.](?:本次(?:实施的)?)?(?:利润分配|权益分派)(?:及资本公积金转增股本)?方案(.*?)(?=三[、.])', full)
    if current is not None:
        amounts.update(float(value) for value in re.findall(
            r'每10股派发现金红利([\d.]+)元(?:人民币)?\(含税', current[1]))
        amounts.update(float(value) for value in re.findall(
            r'每10股派发([\d.]+)元人民币现金\(含税', current[1]))
        amounts.update(float(value) for value in re.findall(
            r'每10股派发现金([\d.]+)元\(含税', current[1]))
        amounts.update(float(value) for value in re.findall(
            r'每10股派([\d.]+)元现金\(含税', current[1]))
        amounts.update(float(value) for value in re.findall(
            r'每10股派发现金股利([\d.]+)元人民币\(含税', current[1]))
    if len(amounts) != 1:
        raise ValueError('missing or ambiguous ten-share cash terms')
    return amounts.pop() / 10


def verify_terms(event, pages):
    first = unicodedata.normalize('NFKC', ''.join(pages[0].split()))
    full = normalized_notice_text(pages)
    if not re.search(r'(?:证券|股票)代码:' + event['code'][2:], first):
        raise ValueError('notice issuer differs from registry')
    dates = [event[key] for key in ('record_day', 'ex_day', 'share_listing_day', 'cash_payment_day')]
    if event.get('source_format') in ('sz_cash_named', 'sz_cash_reviewed', 'sz_cash_reference', 'sz_cash_pre_ex_notice',
                                    'sz_cash_reference_scheme', 'sz_a_cash_reference'):
        if event['capital_transfer_per_share'] != 0 or event['share_listing_day'] is not None:
            raise ValueError('cash-only named notice cannot create share rights')
        source_days = []
        labels = ('股权登记日(?:为)?[:：]?', r'(?:(?:除权)?除息日|除权日\(除息日\))(?:为)?[:：]?', '(?:现金红利|股息)(?:将)?于')
        if event['source_format'] == 'sz_a_cash_reference':
            labels = ('A股股权登记日(?:为)?[:：]',
                      r'A股股权登记日(?:为)?[:：]\d{4}年\d{1,2}月\d{1,2}日,除权除息日(?:为)?[:：]',
                      'A股股东现金红利(?:将)?于')
        for label in labels:
            match = re.search(label + r'(\d{4})年(\d{1,2})月(\d{1,2})日', full)
            if match is None:
                raise ValueError('missing named cash date')
            source_days.append(int(f'{match[1]}{int(match[2]):02}{int(match[3]):02}'))
        if event['source_format'] in ('sz_cash_reference', 'sz_cash_reference_scheme', 'sz_a_cash_reference'):
            unchanged = '实施权益分派前后公司总股本保持不变' in full or '本次权益分派实施后,公司总股本保持不变' in full
            if event['source_format'] == 'sz_a_cash_reference':
                unchanged = '实施权益分派前后公司A股总股本保持不变' in full
            if event['source_format'] == 'sz_cash_reference_scheme':
                scheme = re.search(r'一、权益分派方案(.*?)(?=二、股权登记日)', full)
                unchanged = (scheme is not None and '每10股派' in scheme[1]
                             and not re.search(r'转增|送股|送红股|股份上市|新股上市', full))
            positive_shares = any(Decimal(value) > 0 for value in re.findall(
                r'(?:每10股(?:送红股|转增)|送红股)([\d.]+)股', full))
            if not unchanged or positive_shares:
                raise ValueError('reviewed reference cash needs unchanged total shares')
            amounts = {Decimal(value) / 10 for value in re.findall(
                r'每10股派(?:发现金红利)?([\d.]+)元人民币现金\(含税', full)}
            prefix = 'A股' if event['source_format'] == 'sz_a_cash_reference' else ''
            references = {float(value) for value in re.findall(
                prefix + r'除权除息价格=股权登记日收盘价-([\d.]+)元/股', full)}
            if len(amounts) != 1 or references != {event.get('reference_cash_per_share')}:
                raise ValueError('reviewed actual/reference cash differs from source')
            cash = float(amounts.pop())
        elif event['source_format'] == 'sz_cash_reviewed':
            no_bonus = '不送红股' in full or re.search(r'送红股0(?:\.0+)?股', full)
            if (not no_bonus or not re.search(
                    r'不(?:进行资本公积(?:金)?|以资本公积金)?转增股本', full)
                    or re.search(r'每10股(?:送|转增)', full)):
                raise ValueError('reviewed cash notice needs explicit no-share terms')
            amounts = {float(value) for value in re.findall(r'每10股派([\d.]+)元人民币现金', full)}
            amounts.update(float(value) for value in re.findall(r'每10股派现金([\d.]+)元人民币\(含税', full))
            references = {float(value) for value in re.findall(
                r'除权除息价格=股权登记日收盘价-([\d.]+)元/股', full)}
            references.update(float(value) for value in re.findall(
                r'除权除息参考价格=除权除息日前一日收盘价-按股权登记日的总股本折算每股现金红利\(([\d.]+)元/股\)', full))
            if len(amounts) != 1 or references != {event.get('reference_cash_per_share')}:
                raise ValueError('reviewed gross/reference cash differs from source')
            cash = float(Decimal(str(amounts.pop())) / 10)
        else:
            cash = named_cash_terms(full)
        if event['source_format'] == 'sz_cash_pre_ex_notice' and not (
                event['record_day'] == event['cash_payment_day'] < event['ex_day']
                and event.get('payment_timeline_review') == 'source_payment_on_record_day_unconfirmed'):
            raise ValueError('reviewed pre-ex payment needs explicit source anomaly')
        shares = 0
    elif event.get('source_format') == 'sz_transfer_named':
        current = re.search(r'二、权益分派方案(.*?)(?=三、)', full)
        if current is None or '差异化' in full or '回购专用' in full or '回购专户' in full:
            raise ValueError('reviewed transfer needs a simple current scheme')
        amounts = {Decimal(value) / 10 for value in re.findall(
            r'每10股派发现金红利([\d.]+)元\(含税', current[1])}
        amounts.update(Decimal(value) / 10 for value in re.findall(
            r'每10股派([\d.]+)元人民币现金\(含税', current[1]))
        transfers = {Decimal(value) / 10 for value in re.findall(r'每10股转增([\d.]+)股', current[1])}
        if len(amounts) != 1 or len(transfers) != 1 or re.search(r'每10股送', current[1]):
            raise ValueError('ambiguous reviewed transfer terms')
        cash = float(amounts.pop())
        shares = float(transfers.pop())
        source_days = []
        for label in ('股权登记日为:', '除权除息日为:', '无限售条件流通股的起始交易日为', '现金红利将于'):
            match = re.search(label + r'(\d{4})年(\d{1,2})月(\d{1,2})日', full)
            if match is None:
                raise ValueError('missing reviewed transfer date')
            source_days.append(int(f'{match[1]}{int(match[2]):02}{int(match[3]):02}'))
    elif event.get('source_format') == 'sz_named':
        pattern = r'(\d{4})年(\d{1,2})月(\d{1,2})日'
        source_days = []
        for label in ('股权登记日[:：]', '除权除息日(?:为)?[:：]', '起始交易日为', '现金红利将于'):
            match = re.search(label + pattern, full)
            if match is None:
                raise ValueError('missing named scheduled date')
            source_days.append(int(f'{match[1]}{int(match[2]):02}{int(match[3]):02}'))
        cash = float(re.search(r'每10股派息\(含税\):([\d.]+)元', first)[1]) / 10
        shares = float(re.search(r'每10股转增:([\d.]+)股', first)[1]) / 10
        reference = re.search(r'除权除息价格=\(权益分派股权登记日收盘价-([\d.]+)\)÷\(1\+([\d.]+)%\)', full)
        if reference is None or abs(float(reference[1]) - event['reference_cash_per_share']) > 1e-12 or abs(
                float(reference[2]) / 100 - event['reference_transfer_per_share']) > 1e-12:
            raise ValueError('reference terms disagree with published formula')
    else:
        cash_match = re.search(r'A股每股现金红利(?:人民币)?([\d.]+)', first)
        share_match = re.search(r'每股转增(?:股份)?([\d.]+)股?', first)
        cash = (star_cash_terms(first) if event.get('source_format') == 'star_per_share'
                else float(cash_match[1]) if cash_match else None)
        shares = float(share_match[1]) if share_match else 0
        cash_table = ('每股分配比例' in first and '现金红利发放' in first and '股权登记日' in first
                      and not re.search(r'每股.{0,8}(?:转增|送股|红股)|(?:股份|新股)上市', first))
        if share_match is None and not cash_table and not re.search(r'不(?:进行资本公积(?:金)?|以资本公积金)?转增股本|无送转方案', full):
            raise ValueError('cash-only notice lacks explicit no-transfer statement')
        source_days = [int(f'{year}{int(month):02}{int(day):02}') for year, month, day
                       in re.findall(r'(\d{4})/(\d{1,2})/(\d{1,2})', pages[0])[:len([day for day in dates if day is not None])]]
        if 'reference_cash_per_share' in event:
            virtual = published_reference_cash(full)
            if virtual is None or virtual != event['reference_cash_per_share']:
                raise ValueError('virtual reference cash differs from source')
        if 'reference_transfer_per_share' in event:
            formula = re.search(r'除权\(息\)参考价格=\(前收盘价格-([\d.]+)\)÷\(1\+([\d.]+)\)', full)
            if (formula is None or float(formula[1]) != event.get('reference_cash_per_share')
                    or float(formula[2]) != event['reference_transfer_per_share']):
                raise ValueError('virtual reference transfer differs from source')
    if cash != event['gross_cash_per_share'] or shares != event['capital_transfer_per_share'] or source_days != [day for day in dates if day is not None]:
        raise ValueError('reviewed fields disagree with notice')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--notices', type=Path, nargs='+', required=True)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--orders', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    registry = json.loads(Path(__file__).with_name('verified_distribution_notices.json').read_text(encoding='utf-8'))
    orders = pd.read_csv(args.orders)
    validate_days(orders.day)
    records = []
    for event in registry['events']:
        days = [event[key] for key in ('announcement_day', 'record_day', 'ex_day', 'share_listing_day', 'cash_payment_day')]
        validate_days([day for day in days if day is not None])
        if not (days[0] <= days[1] < days[2] <= days[4]) or (days[3] is not None and days[3] < days[2]):
            raise ValueError('invalid scheduled timeline')
        originals = [directory / event['source_file'] for directory in args.notices
                     if (directory / event['source_file']).is_file()]
        if not originals:
            raise ValueError('original notice missing: ' + event['source_file'])
        for original in originals:
            raw = original.read_bytes()
            if hashlib.sha256(raw).hexdigest() != event['sha256']:
                raise ValueError('original notice hash mismatch')
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            verify_terms(event, [page.get_text() for page in pdf])
        reference = read_reference(args.reference, [event['ex_day'] // 10000])
        history = reference.loc[reference.code.eq(event['code'])].sort_values('day')
        prior = float(history.loc[history.day.lt(event['ex_day']), 'daily_ref_close'].iloc[-1])
        actual = float(history.loc[history.day.eq(event['ex_day']), 'execution_preclose'].iloc[0])
        expected = (prior - event.get('reference_cash_per_share', event['gross_cash_per_share'])) / (
            1 + event.get('reference_transfer_per_share', event['capital_transfer_per_share']))
        if not pd.notna(expected) or not pd.notna(actual) or actual <= 0 or abs(expected - actual) > .011:
            raise ValueError('notice terms do not explain the reference price')
        held = int(orders.loc[orders.code.eq(event['code']) & orders.day.le(event['record_day']), 'signed_shares'].sum())
        records.append(dict(code=event['code'], ex_day=event['ex_day'], prior_close=prior,
                            observed_reference=actual, theoretical_reference=expected,
                            gross_cash_per_share=event['gross_cash_per_share'],
                            capital_transfer_per_share=event['capital_transfer_per_share'],
                            reference_cash_per_share=event.get('reference_cash_per_share', event['gross_cash_per_share']),
                            reference_transfer_per_share=event.get('reference_transfer_per_share', event['capital_transfer_per_share']),
                            original_record_day_shares=held,
                            nominal_gross_cash=held * event['gross_cash_per_share'],
                            nominal_new_shares=held * event['capital_transfer_per_share'],
                            share_listing_day=event['share_listing_day'], cash_payment_day=event['cash_payment_day']))
    args.output.write_text(json.dumps({'settlement_applied': False, 'coverage_complete': False,
                                     'events': records}, indent=2), encoding='utf-8')
    print(json.dumps(records, indent=2))


if __name__ == '__main__':
    main()
