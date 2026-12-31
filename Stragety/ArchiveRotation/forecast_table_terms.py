"""Read attributable-profit terms from explicit three-column forecast tables."""

from decimal import Decimal
import re
import unicodedata


NUMBER = r'[+-]?\d+(?:,\d{3})*(?:\.\d+)?'
UNITS = {'元': Decimal(1), '万元': Decimal(10_000), '亿元': Decimal(100_000_000)}


def normalized(value):
    return unicodedata.normalize('NFKC', ''.join((value or '').split())).replace('−', '-')


def money_range(value):
    """Return monetary endpoints and their displayed rounding quanta in yuan."""
    text = normalized(value)
    match = re.fullmatch(r'(盈利|亏损)?:?(' + NUMBER + r')(亿元|万元|元)?'
                         r'(?:(?:至|到|[-—–~])(' + NUMBER + r')(亿元|万元|元)?)?', text)
    if match is None or not (match[3] or match[5]):
        return None
    first_number = Decimal(match[2].replace(',', ''))
    last_number = Decimal((match[4] or match[2]).replace(',', ''))
    first_unit = UNITS[match[3] or match[5]]
    last_unit = UNITS[match[5] or match[3]] if match[4] else first_unit
    first = first_number * first_unit
    last = last_number * last_unit
    first_quantum = Decimal(1).scaleb(first_number.as_tuple().exponent) * first_unit
    last_quantum = Decimal(1).scaleb(last_number.as_tuple().exponent) * last_unit
    if match[1] == '亏损':
        first = -abs(first)
        last = -abs(last)
    elif match[1] == '盈利' and min(first, last) < 0:
        return None
    return ((first, last, first_quantum, last_quantum) if first <= last
            else (last, first, last_quantum, first_quantum))


def growth_ranges(value):
    number = '(' + NUMBER + ')'
    pattern = (r'(?:比上年同期|较上年同期|同比)(增长|增加|上升|下降|减少):?' + number
               + r'%(?:(?:至|到|[-—–~])' + number + r'%)?(?![-—–~至到])')
    ranges = set()
    for direction, low, high in re.findall(pattern, normalized(value)):
        first = Decimal(low.replace(',', ''))
        last = Decimal((high or low).replace(',', ''))
        if direction in ('下降', '减少'):
            first = -abs(first)
            last = -abs(last)
        ranges.add((min(first, last), max(first, last)))
    return ranges


def attributable_table(rows):
    if not rows or [normalized(cell) for cell in rows[0]] != ['项目', '本报告期', '上年同期']:
        return None
    if any(len(row) != 3 for row in rows):
        return None
    positions = [index for index, row in enumerate(rows[1:], 1)
                 if re.fullmatch(r'归属于(?:上市公司|母公司)股东的?净利润', normalized(row[0]))]
    if len(positions) != 1:
        return None
    position = positions[0]
    row = rows[position]
    current_text = re.split(r'(?:比上年同期|同比)', normalized(row[1]), maxsplit=1)[0]
    current = money_range(current_text)
    previous = money_range(row[2])
    if current is None or previous is None or previous[0] != previous[1]:
        return None
    continuation = [row[1] or '']
    for following in rows[position + 1:]:
        if normalized(following[0]):
            break
        continuation.append(following[1] or '')
    ranges = growth_ranges(''.join(continuation))
    literal = next(iter(ranges)) if len(ranges) == 1 else None
    base = previous[0]
    if base > 0 and current[0] > 0:
        state = 'positive_profit'
    elif base < 0 and current[0] > 0:
        state = 'turnaround'
    elif base < 0 and current[1] < 0:
        state = 'continuing_loss'
    elif base > 0 and current[1] < 0:
        state = 'profit_to_loss'
    else:
        state = 'mixed_or_zero'
    calculated = tuple((amount / base - 1) * 100 for amount in current) if base > 0 else None
    half = Decimal('.5')
    compatible_base = None
    agrees = False
    if literal and calculated and base - previous[2] * half > 0:
        base_low = base - previous[2] * half
        base_high = base + previous[2] * half
        feasible = True
        # Both forecast endpoints must be compatible with ONE common base.
        for amount, quantum, reported in zip(current[:2], current[2:], literal):
            amount_low = amount - quantum * half
            amount_high = amount + quantum * half
            percentage_half = Decimal(1).scaleb(reported.as_tuple().exponent) * half
            ratio_low = 1 + (reported - percentage_half) / 100
            ratio_high = 1 + (reported + percentage_half) / 100
            if ratio_high > 0:
                base_low = max(base_low, amount_low / ratio_high)
            elif ratio_high < 0:
                base_high = min(base_high, amount_low / ratio_high)
            elif amount_low > 0:
                feasible = False
            if ratio_low > 0:
                base_high = min(base_high, amount_high / ratio_low)
            elif ratio_low < 0:
                base_low = max(base_low, amount_high / ratio_low)
            elif amount_high < 0:
                feasible = False
        agrees = feasible and base_low <= base_high
        compatible_base = (base_low, base_high) if agrees else None
    return dict(metric='attributable_net_profit', current_profit_low_yuan=format(current[0].normalize(), 'f'),
                current_profit_high_yuan=format(current[1].normalize(), 'f'),
                previous_profit_yuan=format(base.normalize(), 'f'), profit_state=state,
                literal_growth_low_pct=str(literal[0]) if literal else None,
                literal_growth_high_pct=str(literal[1]) if literal else None,
                calculated_growth_low_pct=str(calculated[0]) if calculated else None,
                calculated_growth_high_pct=str(calculated[1]) if calculated else None,
                distinct_growth_ranges=len(ranges), positive_base_growth_verified=agrees,
                arithmetic_rule='overlapping_intervals_at_reported_decimal_precision',
                monetary_rounding_quanta_yuan=[str(q) for q in (*current[2:], previous[2])],
                compatible_previous_profit_interval_yuan=[str(value) for value in compatible_base] if compatible_base else None,
                literal_cells=dict(current=row[1], previous=row[2], growth_continuation=continuation))
