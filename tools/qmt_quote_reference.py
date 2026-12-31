"""Read-only reference prices for the Pipe monitor. Never synthesizes price limits."""
from datetime import datetime, timedelta
import math


def checked_previous(day, previous, daily, opening):
    if len(daily) != 2 or len(opening) != 1:
        return None
    prior, today = daily
    first = opening[0]
    if [str(row['stime']) for row in daily] != [previous, day]:
        return None
    if str(first['stime']) != day + '093000':
        return None
    if not all(float(row['volume']) > 0 for row in (prior, today, first)):
        return None
    value = float(today['preClose'])
    if not math.isfinite(value) or value <= 0:
        return None
    for other in (prior['close'], first['preClose']):
        if not math.isclose(value, float(other), rel_tol=0, abs_tol=1e-7):
            return None
    return round(value, 6)


def read_references(call, codes, day):
    """Cross-check unadjusted SH/SZ bars without cache healing or subscriptions."""
    since = (datetime.strptime(day, '%Y%m%d') - timedelta(days=15)).strftime('%Y%m%d')
    previous = {}
    for exchange in sorted({code.split('.')[-1] for code in codes} & {'SH', 'SZ'}):
        dates = call('get_trading_dates', dict(market=exchange, start_time=since,
                     end_time=day, count=-1), timeout_seconds=2, use_formula=False)
        if len(dates) >= 2 and dates[-1] == day and since <= dates[-2] < day:
            previous[exchange] = dates[-2]
    if not previous:
        return {}

    def bars(period, start, end):
        params = dict(field_list=['preClose', 'close', 'volume'], stock_list=codes,
                      period=period, start_time=start, end_time=end, count=-1,
                      dividend_type='none', fill_data=False, subscribe=False)
        return call('get_market_data_ex', params, timeout_seconds=2, use_formula=False)

    daily = bars('1d', min(previous.values()), day)
    opening = bars('1m', day + '093000', day + '093000')
    verified = {}
    for code in codes:
        prior = previous.get(code.split('.')[-1])
        if prior and code in daily and code in opening:
            value = checked_previous(day, prior, daily[code].tail(2).to_dict('records'),
                                     opening[code].to_dict('records'))
            if value is not None:
                verified[code] = value
    return verified


def valid_limits(detail):
    """Check ordering and price granularity without guessing the limit ratio."""
    try:
        low = float(detail['DownStopPrice'])
        high = float(detail['UpStopPrice'])
        prev = float(detail['PreClose'])
        step = float(detail['PriceTick'])
        return (0 < low < prev < high and step > 0
                and all(math.isfinite(v) for v in (low, high, step))
                and all(abs(v / step - round(v / step)) < 1e-6 for v in (low, high)))
    except (KeyError, ValueError, TypeError, OverflowError):
        return False


def assess(day, tick, detail, ref):
    """Keep raw fields intact. Reference is for display only."""
    flags = []
    current = str(detail.get('TradingDay')) == day
    if not current:
        flags.append('stale_contract')
    if ref is None:
        flags.append('unverified_reference')
    elif any(not math.isclose(float(raw or 0), ref, rel_tol=0, abs_tol=1e-7)
             for raw in (detail.get('PreClose'), tick.get('lastClose'))):
        flags.append('reference_conflict')
    if not flags and (not valid_limits(detail) or not (
            float(detail['DownStopPrice']) <= tick['lastPrice'] <= float(detail['UpStopPrice']))):
        flags.append('outside_limits')
    return flags
