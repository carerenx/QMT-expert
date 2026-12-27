"""Only the last 20 known daily rows enter a watch list. No execution. V186.md."""
from datetime import date,timedelta
from lead_order_core import combine,lists
from order_guard import guard


def week_groups(days):
    guard(days==sorted(set(days)) and days,"bad calendar")
    result = {}
    for day in days:
        parsed = date.fromisoformat(day)
        guard(parsed.weekday()<5 and day>="2020-01-01","bad session")
        monday = (parsed-timedelta(days=parsed.weekday())).isoformat()
        result.setdefault(monday,[]).append(day)
    return result


def prepare(codes,close,reference,horizon):
    guard(type(horizon) is int and horizon in (3,5),"wrong window")
    ranks = [lists(codes,close,reference,h) for h in range(1,horizon+1)]
    union = list(dict.fromkeys(c for pair in ranks for c in combine(pair,10)))
    tomorrow = combine(ranks[0],10)
    full = combine(ranks[0],len(codes)-1)
    guard(set(union)<=set(full) and set(tomorrow)<=set(union),"bad union")
    return dict(ranks=ranks,week=union,control=full[:len(union)],base=tomorrow,full=full)


def extend(start,revised=None):
    if revised is None:
        return start["week"],start["week"]
    guard(set(start["full"])==set(revised["full"]),"universe changed")
    fixed = start["week"]
    extra = [c for c in revised["week"] if c not in fixed]
    alternative = [c for c in start["full"] if c not in fixed][:len(extra)]
    return fixed+extra,fixed+alternative
