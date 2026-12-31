"""Date-consistent disclosure groups, not approved financial trading signals.

Use an observed 2020+ trading calendar. Information becomes usable at the
first trading morning AFTER one full session strictly after its publication
date. Apply the same delay to favourable forecasts and adverse updates.
Midnight date buckets are not treated as observed release times. Same-day
documents remain one ambiguous group; an unknown new version must not be
silently replaced by an older favourable forecast. First-ever publication
and complete issuer history are not established by this metadata helper.
"""

from bisect import bisect_right
from datetime import datetime, timedelta, timezone

from Stragety.ArchiveRotation.date_scope import validate_days


def disclosure_groups(notices, trading_days):
    days = [int(day) for day in trading_days]
    validate_days(days)
    if not days or days != sorted(set(days)):
        raise ValueError('an ordered unique observed trading calendar is required')
    documents = {}
    seen_files = set()
    for notice in notices:
        if notice['file'] in seen_files:
            raise ValueError('duplicate disclosure original')
        seen_files.add(notice['file'])
        published = datetime.strptime(notice['publication_date'], '%Y-%m-%d').date()
        publication_day = int(published.strftime('%Y%m%d'))
        validate_days([publication_day])
        timestamp = notice.get('publication_timestamp')
        bucket = (datetime.fromtimestamp(timestamp / 1000, timezone(timedelta(hours=8))).date()
                  if timestamp is not None else None)
        if bucket != published:
            raise ValueError('missing or inconsistent publication date bucket')
        information_date = datetime.strptime(notice.get('information_date', notice['publication_date']), '%Y-%m-%d').date()
        if information_date < published:
            raise ValueError('scope confirmation cannot predate publication')
        documents.setdefault((notice['code'], publication_day), []).append(notice)
    groups = []
    originals_seen = set()
    for (code, published), entries in sorted(documents.items()):
        information_day = max(int(row.get('information_date', row['publication_date']).replace('-', '')) for row in entries)
        decision = bisect_right(days, information_day)
        has_original = any(not row['is_revision'] for row in entries)
        revision = any(row['is_revision'] for row in entries)
        groups.append(dict(code=code, publication_day=published, information_day=information_day,
                           decision_day=days[decision] if decision < len(days) else None,
                           ready_day=days[decision + 1] if decision + 1 < len(days) else None,
                           source_files=sorted(row['file'] for row in entries),
                           same_day_ambiguous=len(entries) > 1, revision_or_supplement=revision,
                           revision_without_observed_original=revision and code not in originals_seen and not has_original,
                           actual_release_time_verified=False, first_ever_publication_verified=False))
        if has_original:
            originals_seen.add(code)
    return groups


def latest_ready_group(groups, code, morning_day):
    validate_days([morning_day])
    available = [group for group in groups if group['code'] == code
                 and group['ready_day'] is not None and group['ready_day'] <= morning_day]
    return max(available, key=lambda row: (row['ready_day'], row['publication_day'])) if available else None
