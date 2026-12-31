"""Bound FIFO cash-dividend tax by economic holding episodes, offline only.

Check: python -m pytest -q Stragety/ArchiveRotation/test_tax_position_episodes.py
Use2020+ frozen orders and source-verified held distributions. A new episode
starts only after shares AND pending stock entitlements have reached zero.
Unknown share-acquisition dates quarantine that episode, not future cash-only
episodes. Stock entitlements count from record close for the flat-position
test; this does NOT assert their tax registration or listing date. Actual
trade/T+1/listing validity must already have been independently audited.
No cash replay, broker rounding, share-income tax or net-return claim.
See StrategicResearchDirectionsAndEffectivenessRecords.md.
"""

from collections import defaultdict

from Stragety.ArchiveRotation.audit_dividend_cash_tax import audit_cash_tax
from Stragety.ArchiveRotation.date_scope import validate_days


def audit_position_episodes(nav, orders, movements, candidates):
    validate_days(nav.day)
    if len(orders):
        validate_days(orders.day)
    source_map = {(event['code'], event['ex_day']): event for event in candidates}
    if len(source_map) != len(candidates):
        raise ValueError('ambiguous source event')
    ex_events = [event for event in movements if event['kind'] == 'ex_rights']
    records = defaultdict(list)
    for event in ex_events:
        source = source_map[event['code'], event['ex_day']]
        if source['record_day'] not in set(nav.day) or source['record_day'] >= source['ex_day']:
            raise ValueError('record date outside account or invalid')
        records[source['record_day']].append(event)
    order_days = dict(tuple(orders.groupby('day')))
    owned = defaultdict(int)
    sequence = defaultdict(int)
    current = {}
    episodes = {}
    aliases = {}
    event_alias = {}
    day_alias = {}
    for day in nav.day:
        trades = order_days.get(day)
        net = (trades.groupby('code', sort=False).signed_shares.sum().to_dict()
               if trades is not None else {})
        needed = set(net) | {event['code'] for event in records.get(day, [])}
        for code in sorted(needed):
            change = int(net.get(code, 0))
            if owned[code] == 0:
                if change <= 0:
                    raise ValueError('empty position cannot sell or receive held distribution')
                sequence[code] += 1
                alias = f'{code}@{sequence[code]}'
                current[code] = alias
                aliases[alias] = code
                episodes[alias] = dict(code=code, holding_episode=sequence[code],
                                       start=int(day), flat_day=None, held_share_events=[])
            alias = current[code]
            day_alias[int(day), code] = alias
            owned[code] += change
            if owned[code] < 0:
                raise ValueError('economic inventory below zero')
            for event in records.get(day, []):
                if event['code'] != code:
                    continue
                if event['recorded_shares'] <= 0 or event['recorded_shares'] > owned[code]:
                    raise ValueError('record-date holding exceeds economic inventory')
                key = (code, event['ex_day'])
                if key in event_alias:
                    raise ValueError('duplicate held event')
                event_alias[key] = alias
                bonus = event['new_shares']
                if bonus < 0 or int(bonus) != bonus:
                    raise ValueError('explicit integer share entitlements required')
                owned[code] += int(bonus)
                if bonus:
                    episodes[alias]['held_share_events'].append(event['ex_day'])
            if owned[code] == 0:
                episodes[alias]['flat_day'] = int(day)
    mapped_orders = orders.copy()
    if len(mapped_orders):
        mapped_orders['code'] = [day_alias[int(row.day), row.code] for row in orders.itertuples(index=False)]
    mapped_events = [dict(event, code=event_alias[event['code'], event['ex_day']]) for event in ex_events]
    mapped_sources = [dict(source_map[event['code'], event['ex_day']],
                          code=event_alias[event['code'], event['ex_day']]) for event in ex_events]
    result = audit_cash_tax(nav, mapped_orders, mapped_events, mapped_sources)
    quarantined = result['quarantined_codes']
    for key in ('charges', 'unresolved_calendar', 'quarantined_events'):
        for entry in result[key]:
            alias = entry['code']
            entry['code'] = aliases[alias]
            entry['holding_episode'] = episodes[alias]['holding_episode']
    result.update(method='fixed_order_path_daily_net_episode_cash_tax_audit',
                  quarantined_codes=sorted({aliases[alias] for alias in quarantined}),
                  quarantined_episodes=[episodes[alias] for alias in quarantined],
                  holding_episodes=list(episodes.values()),
                  pending_stock_entitlements_counted_for_flatness=True,
                  stock_tax_acquisition_dates_inferred=False)
    return result
