"""Verified suspension valuations; these are not exchange-traded bars.

000831: official notices 2026-038 and 2026-043, verified 2026-11-16.
https://static.cninfo.com.cn/finalpage/2026-10-31/1225649917.PDF
https://static.cninfo.com.cn/finalpage/2026-11-14/1225671894.PDF
Intervals include the suspension start and exclude the resumption date.
"""


def is_suspended(code, date):
    return code == '000831.SZ' and '20261102' <= date < '20261116'


def suspension_valuations(frame, code, dates):
    """Fill only officially verified suspended sessions after a real close.

    Raw and adjusted series are processed separately using their own closes.
    Preserve source frames and mark valuation rows explicitly.
    """
    result = frame.copy()
    result['suspended'] = False
    for date in sorted(set(dates)):
        if not is_suspended(code, date):
            continue
        previous = result.loc[result.index < date]
        if previous.empty:
            raise ValueError('No previous close for verified suspension: ' + code)
        close = float(previous.close.iloc[-1])
        if date in result.index:
            row = result.loc[date]
            if not row[['open', 'high', 'low', 'close']].eq(close).all() or row.volume != 0 or row.amount != 0:
                raise ValueError('Market data conflicts with verified suspension: ' + code)
        else:
            result.loc[date, ['open', 'high', 'low', 'close', 'volume', 'amount']] = [close, close, close, close, 0., 0.]
        result.loc[date, 'suspended'] = True
    return result.sort_index()
