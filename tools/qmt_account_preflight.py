"""只读检查 python -m tools.qmt_account_preflight。不发送、修改或撤销委托。
授权目标为普通账户全自动换股，可用全部现金，单标的 25%，回撤 35% 停止新增风险。
本工具只检查预算，不能代替券商权限、交易时段、订单或成交校验。
"""
from decimal import Decimal, ROUND_DOWN

from tools.qmt_close_watch import connect, snapshot


MAX_WEIGHT = Decimal('0.25')
MAX_DRAWDOWN = Decimal('0.35')
ZERO = Decimal('0')


def buy_budget(nav, cash, held, peak, pending):
    """金额均为 Decimal。peak 为出入金校正到当前份额的账户高点。"""
    if pending or peak is None:
        return ZERO
    if not all(v.is_finite() and v >= 0 for v in (nav, cash, held, peak)):
        return ZERO
    if not nav or peak < nav or nav <= peak * (1 - MAX_DRAWDOWN):
        return ZERO
    room = nav * MAX_WEIGHT - held
    return max(ZERO, min(cash, room)).quantize(Decimal('.01'), rounding=ROUND_DOWN)


def check(side, kind, price, volume, available, budget, fees, permitted):
    """单笔现金账户限价预检。仅对已核验权限的标的放行预算检查。"""
    if permitted is not True or kind != 'LIMIT' or type(volume) is not int or volume <= 0:
        return False
    if not price.is_finite() or price <= 0:
        return False
    if side == 'SELL':
        return volume <= available
    return (side == 'BUY' and fees.is_finite() and fees >= 0 and budget.is_finite()
            and price * volume + fees <= budget)


def main():
    client, _ = connect()
    ping = client.call('ping')
    if ping.get('account_type') != 'STOCK':
        raise RuntimeError('仅支持普通证券账户')
    asset, positions, trades, orders = snapshot(client)
    nav = Decimal(str(asset['total_asset']))
    cash = Decimal(str(asset['cash']))
    print('Pipe 委托开关', ping.get('allow_order_methods'), '当日成交', len(trades), '可撤委托', len(orders))
    print('总资产', nav, '可用现金', cash, '单标的上限', (nav * MAX_WEIGHT).quantize(Decimal('.01'), rounding=ROUND_DOWN))
    for p in positions:
        print(p['stock_code'], '仓位', format(Decimal(str(p['market_value'])) / nav, '.2%'), '可卖', p['available'])
    print('未接入校正高点，新增买入预算', buy_budget(nav, cash, ZERO, None, bool(orders)))
    print('只读检查，自动执行未启动')


if __name__ == '__main__':
    main()
