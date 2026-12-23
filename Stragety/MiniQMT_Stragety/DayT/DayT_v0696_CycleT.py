# 离线回测 python -m backtest.fiber_cycle_t，无实盘入口。见 DayT_v0696_CycleT.md。
# 周期 80 日涨 80% 后跟踪峰值，回撤 17.5% 退出，新高或深跌 47.5% 且达 MA6 恢复。
# 主检未跟踪且留 200 股，动态卖线加 0.15%，两分钟后回落 0.2% 卖一手。
# ATR 的 15%（熊市 20%）价差后反弹 0.1% 买回，逆涨 2% 或 14:50 起强制尝试。
# 固定原卖点另查正负 2% 先触发、30 分钟和 14:50 买回，前两者另做连续账户回放。
from Stragety.MiniQMT_Stragety.core.instrument_rules import round_price
from Stragety.MiniQMT_Stragety.core.intraday_cost import fee


def reversal(mark, signal):
    if not signal['do_short']:
        return None
    trigger = round_price(signal['sell_trigger']*1.0015, .01, 'ceil')
    peak = 0.
    armed = None
    for j in range(9, 199):
        if armed is None:
            if mark[j] < trigger:
                continue
            armed = j
        peak = max(peak, mark[j])
        if j-armed >= 2 and mark[j] <= peak*.998:
            mult = .20 if signal['trend'] == 'bear' else .15
            return j, signal['atr_pct']*mult
    return None


def session(b, i, cash, slip, hit, exit_rule='atr'):
    j, drop = hit
    mark = b['mark'][i]
    opening = b['open'][i]
    volume = b['volume'][i]
    prev = b['previous'][i]
    bid = round(mark[j]*.997, 2)
    cap = round(prev*1.10, 2)
    costs = fee(bid, -100)+fee(bid*(1-drop), 100)+2.
    if (abs(mark[j]/prev-1) >= .08 or min(volume[j-4:j+1]) < 100
            or (drop-.001)*bid*100 < 3*costs
            or cash+100*bid-fee(bid, -100) < 100*cap+fee(cap, 100)):
        return []
    fills = []
    low = float('inf')
    ready = False
    for k in range(j, 235):
        if fills:
            sale = fills[0][2]
            low = min(low, mark[k])
            ready = ready or k >= 229
            if exit_rule == 'atr':
                ready = (ready or mark[k] >= sale*1.02
                         or (low <= sale*(1-drop) and mark[k] >= low*1.001))
            elif exit_rule == 'symmetric':
                ready = ready or mark[k] >= sale*1.02 or mark[k] <= sale*.98
            elif exit_rule == 'minutes':
                ready = ready or k-j >= 30
            elif exit_rule != 'late':
                raise ValueError(exit_rule)
            if not ready:
                continue
        side = 1 if fills else -1
        price = round(opening[k+1]+side*slip*.01, 2)
        limit = round(mark[k]*(1+side*.003), 2)
        charge = fee(price, side*100)
        if (min(volume[k:k+2]) < 100 or abs(opening[k+1]/prev-1) >= .095
                or side*(price-limit) > 0 or (fills and cash < price*100+charge)):
            if not fills:
                return []
            continue
        fills.append((k+1, side*100, price, charge))
        cash -= side*100*price+charge
        if len(fills) == 2:
            break
    return fills
