"""Scheduled gross distribution assets; never infer entitlements from gaps.

Check: python -m pytest -q Stragety/ArchiveRotation/test_distribution_book.py
Record-close snapshots create rights at ex-date. Cash becomes spendable on
the first trading open AFTER both the ex-date and announced payment date, conservatively
avoiding an invented intraday receipt time. Shares become sellable on listing date.
No tax settlement or actual broker receipt is asserted. Fractional shares
default to rejection; explicit floor/ceiling scenarios are assumptions only.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
import hashlib
import json
import math

from Stragety.ArchiveRotation.date_scope import validate_days


@dataclass(frozen=True)
class Distribution:
    code: str
    announcement_day: int
    record_day: int
    ex_day: int
    cash_payment_day: int
    share_listing_day: int | None
    gross_cash_per_share: float
    capital_transfer_per_share: float
    ex_reference: float
    source: str

    def __post_init__(self):
        days = [self.announcement_day, self.record_day, self.ex_day, self.cash_payment_day]
        if self.share_listing_day is not None:
            days.append(self.share_listing_day)
        validate_days(days)
        if (not self.announcement_day <= self.record_day < self.ex_day
                or self.cash_payment_day < self.record_day):
            raise ValueError('invalid distribution timeline')
        if self.capital_transfer_per_share > 0 and (self.share_listing_day is None or self.share_listing_day < self.ex_day):
            raise ValueError('new shares need an explicit valid listing day')
        values = [self.gross_cash_per_share, self.capital_transfer_per_share, self.ex_reference]
        if not self.source or not all(math.isfinite(value) for value in values) or min(values[:2]) < 0 or self.ex_reference <= 0:
            raise ValueError('explicit finite distribution terms/reference/source required')


class DistributionBook:
    def __init__(self, events, start_day, fractional_allocation='reject'):
        validate_days([start_day])
        if fractional_allocation not in ('reject', 'floor', 'ceiling'):
            raise ValueError('unknown fractional allocation scenario')
        self.fractional_allocation = fractional_allocation
        self.events = sorted([event for event in events if event.ex_day >= start_day], key=lambda event: (event.ex_day, event.code))
        self.keys = {(event.ex_day, event.code) for event in self.events}
        if len(self.keys) != len(self.events):
            raise ValueError('ambiguous distribution events')
        self.recorded = {(event.ex_day, event.code): (0, None) for event in self.events if event.record_day < start_day}
        self.applied = set()
        self.paid = set()
        self.listed = set()
        self.cash_receivable = {}
        self.share_receivable = {}
        self.entries = []
        self.last_open = None

    @property
    def pending_codes(self):
        return {code for (_, code), shares in self.share_receivable.items() if shares}

    def asset_value(self, marks):
        return sum(self.cash_receivable.values()) + sum(shares * marks[code] for (_, code), shares in self.share_receivable.items() if shares)

    def pending_shares(self, code):
        return sum(shares for (_, pending_code), shares in self.share_receivable.items() if pending_code == code)

    def record_close(self, day, holding, opened=None):
        validate_days([day])
        for event in self.events:
            if event.record_day != day:
                continue
            key = (event.ex_day, event.code)
            if key in self.recorded:
                raise ValueError('record-date snapshot repeated')
            self.recorded[key] = (holding.get(event.code, 0), (opened or {}).get(event.code))

    def open_session(self, day, holding, marks, opened=None):
        validate_days([day])
        if self.last_open is not None and day <= self.last_open:
            raise ValueError('distribution sessions must advance')
        self.last_open = day
        credit = 0.
        for event in self.events:
            key = (event.ex_day, event.code)
            if event.ex_day <= day and key not in self.applied:
                if key not in self.recorded:
                    raise ValueError(f'missing record snapshot: {key}')
                shares = self.recorded[key][0]
                bonus = Decimal(shares) * Decimal(str(event.capital_transfer_per_share))
                unrounded_bonus = bonus
                if bonus != bonus.to_integral_value():
                    if self.fractional_allocation == 'reject':
                        raise ValueError(f'unresolved fractional allocation: {key} {bonus}')
                    bonus = bonus.to_integral_value(rounding=(ROUND_FLOOR if self.fractional_allocation == 'floor' else ROUND_CEILING))
                cash = float(Decimal(shares) * Decimal(str(event.gross_cash_per_share)))
                self.cash_receivable[key] = cash
                self.share_receivable[key] = int(bonus)
                if event.code in holding or bonus:
                    marks[event.code] = event.ex_reference
                self.applied.add(key)
                if shares:
                    self.entries.append(dict(day=int(day), code=event.code, kind='ex_rights', recorded_shares=int(shares),
                                             gross_cash=cash, new_shares=int(bonus), reference=event.ex_reference,
                                             ex_day=event.ex_day, source=event.source))
                    if bonus != unrounded_bonus:
                        self.entries[-1].update(unrounded_new_shares=str(unrounded_bonus),
                                                fractional_allocation_scenario=self.fractional_allocation,
                                                actual_fractional_allocation_verified=False)
            if key not in self.applied:
                continue
            if max(event.cash_payment_day, event.ex_day) < day and key not in self.paid:
                cash = self.cash_receivable.pop(key)
                credit += cash
                self.paid.add(key)
                if cash:
                    self.entries.append(dict(day=int(day), code=event.code, kind='scheduled_gross_payment', cash=cash, ex_day=event.ex_day))
            if event.share_listing_day is not None and event.share_listing_day <= day and key not in self.listed:
                bonus = self.share_receivable.pop(key)
                if bonus:
                    holding[event.code] = holding.get(event.code, 0) + bonus
                    if opened is not None and self.recorded[key][1] is not None:
                        opened.setdefault(event.code, self.recorded[key][1])
                    self.entries.append(dict(day=int(day), code=event.code, kind='scheduled_shares_listed', shares=bonus, ex_day=event.ex_day))
                self.listed.add(key)
        return credit


def load_distributions(path, notice_dirs, reference):
    """Recheck candidate originals and price references before diagnostic use."""
    import pandas as pd
    import pymupdf
    from Stragety.ArchiveRotation.verify_distribution_notices import verify_terms
    validate_days(reference.day)
    reference = reference.sort_values(['code', 'day']).copy()
    reference['prior_close'] = reference.groupby('code').daily_ref_close.shift()
    quotes = reference.set_index(['day', 'code'])
    result = []
    for event in json.loads(path.read_text(encoding='utf-8'))['candidates']:
        if not reference.day.min() <= event['ex_day'] <= reference.day.max():
            continue
        if event['review_status'] not in ('manual', 'machine_candidate'):
            raise ValueError('unsupported source review status')
        originals = [directory / event['source_file'] for directory in notice_dirs
                     if (directory / event['source_file']).is_file()]
        if not originals:
            raise ValueError('original notice missing: ' + event['source_file'])
        for original in originals:
            raw = original.read_bytes()
            if hashlib.sha256(raw).hexdigest() != event['sha256']:
                raise ValueError('notice hash changed: ' + str(original))
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            verify_terms(event, [page.get_text() for page in pdf])
        quote = quotes.loc[(event['ex_day'], event['code'])]
        expected = (quote.prior_close - event.get('reference_cash_per_share', event['gross_cash_per_share'])) / (
            1 + event.get('reference_transfer_per_share', event['capital_transfer_per_share']))
        if not pd.notna(expected) or not pd.notna(quote.execution_preclose) or abs(expected - quote.execution_preclose) > .011:
            raise ValueError('notice reference mismatch: ' + event['source_file'])
        result.append(Distribution(event['code'], event['announcement_day'], event['record_day'], event['ex_day'],
                                   event['cash_payment_day'], event['share_listing_day'], event['gross_cash_per_share'],
                                   event['capital_transfer_per_share'], float(quote.execution_preclose),
                                   event['review_status'] + ':' + event['source_url'] + '#sha256=' + event['sha256']))
    return result
