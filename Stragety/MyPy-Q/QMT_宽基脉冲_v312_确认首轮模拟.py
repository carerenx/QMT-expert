# -*- coding: utf-8 -*-
# 离线自检 python Stragety/MyPy-Q/QMT_宽基脉冲_v312_确认首轮模拟.py --check
# QMT内置Python，510300.SH主图1分钟，开盘前运行模型。仅行情和本机模拟，无实盘入口。
# 十点信号在10:02至10:05前核算。原105股20日成交额中位≥1亿，3<价<90，有量且绝对涨跌<9.3%。
# 510300十日跌超4%优先取高波动五股持12日，半仓，前三日修复后第4日加仓。
# 否则三日涨超2.5%取滞后动量五股持3日。先卖后买，前两根量的1%，限价±1%。
# 首批按整数分合计2%预留，再与未进位余额比较。算术核查见同名说明。
# 首日09:35至10:00前读取已有510300分时。仅共同可开时参加首轮。
# 到期下一交易日只卖，保留锁定股和应收。结清后不续开。同一用户每个本金独立一次。
# 用已结束的分钟线模拟，买取高卖取低，最多11根，延后两根确认。说明见 QMT_宽基脉冲_v312_确认首轮模拟.md
import datetime
import json
import math
import os
import statistics
import sys
import threading


CAPITAL_FEN = 5000000
NAME = "Impulse312_" + str(CAPITAL_FEN) + "fen"
MODE = "PAPER"
INITIAL_CASH = CAPITAL_FEN / 100.
SELL_EXTRA = .0005
ACTIONS = {}  # (除权日, 代码) -> (登记股数, 已核参考价, 新增股数, 上市日, 现金合计, 入账日)
ETF = "510300"
STOCKS = """
000001 000063 000157 000333 000538 000568 000625 000630 000651 000661 000725 000768 000858 000895 000938
000960 000963 002001 002007 002008 002044 002049 002050 002074 002129 002179 002230 002236 002241 002371
002415 002422 002456 002460 002466 002475 002594 002601 002709 002714 002812 002916 600000 600016 600019
600025 600028 600030 600031 600036 600050 600085 600104 600111 600150 600183 600196 600276 600309 600362
600392 600406 600436 600438 600487 600489 600519 600522 600536 600547 600570 600584 600585 600588 600600
600660 600690 600703 600760 600809 600887 600900 601012 601088 601100 601138 601166 601288 601318 601398
601600 601601 601633 601668 601688 601766 601857 601899 603019 603259 603288 603501 603799 603986 603993
""".split()
CODES = [ETF] + STOCKS
_LOCK = threading.Lock()
_RUNTIME = {}


def _log(message):
    print("[{}] {} {}".format(datetime.datetime.now().strftime("%H:%M:%S"), NAME, message))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def number(value, positive=False):
    result = float(value)
    require(math.isfinite(result) and (result > 0 if positive else result >= 0), "无效量价或资金")
    return result


def product(values):
    result = 1.
    for value in values:
        result *= value
    return result


def symbol(code):
    return code + (".SH" if code[0] in "56" else ".SZ")


def new_day(old, day, dates, history, quotes, opening):
    """history[code] = 20 (close, adjusted previous close, amount) tuples, oldest first."""
    require(len(dates) == 20 and sorted(set(dates)) == dates and "20200101" <= dates[0]
            and dates[-1] < day, "历史交易日不完整")
    require(not old or old["day"] == dates[-1], "账户或观察日历中断，请核查持有期")
    require(set(opening) <= set(STOCKS) and len(opening) <= 5, "非本策略持仓")
    ratios = {}
    eligible = []
    for code in CODES:
        bars = history[code]
        require(len(bars) == 20, "历史不足 " + code)
        ratios[code] = [number(x[0], True) / number(x[1], True) for x in bars]
        q = quotes[code]
        price = number(q["close"], True)
        volume = number(q["volume"])
        change = price / number(q["ref"], True)
        require(all(abs(x - 1) < .12 for x in ratios[code] + [change]), "复核参考价 " + code)
        turnover = statistics.median(number(x[2]) for x in bars)
        if code != ETF and turnover >= 1e8 and 3 < price < 90 and volume and abs(change - 1) < .093:
            eligible.append(code)
    anchor = quotes[ETF]["close"]
    require(quotes[ETF]["volume"] > 0, "指数基金无量")
    today = anchor / quotes[ETF]["ref"]
    long_move = product(ratios[ETF][-9:]) * today - 1
    short_move = product(ratios[ETF][-2:]) * today - 1
    mode = "cash"
    left = 0
    targets = []
    confirmed = False
    if old and old["left"]:
        left = old["left"] - 1
        mode = old["mode"]
        targets = old["targets"][:]
        anchor = old["anchor"]
        confirmed = old["confirmed"]
        if mode == "dip" and left == 8:
            recovery = history[ETF][-3][0] / anchor * product(ratios[ETF][-2:]) - 1
            confirmed = recovery > 1e-12
    elif (not (old and old["clock"]["first"]) and len(eligible) >= 5
          and (long_move < -.04 or short_move > .025)):
        if long_move < -.04:
            mode = "dip"
            left = 11
            scores = {c: statistics.stdev(math.log(x) for x in ratios[c]) for c in eligible}
        else:
            mode = "jump"
            left = 2
            scores = {c: product(ratios[c][:10]) for c in eligible}
        targets = sorted(eligible, key=lambda c: (-scores[c], c))[:5]
    exposure = .5 if mode == "dip" and not confirmed else 1.
    refill = mode == "dip" and left == 8 and confirmed and set(opening) <= set(targets)
    return dict(day=day, mode=mode, left=left, targets=targets, anchor=anchor, confirmed=confirmed,
                exposure=exposure, refill=refill, eligible=len(eligible), long_move=long_move,
                short_move=short_move, opening=dict(opening), positions=dict(opening),
                refs={c: quotes[c]["ref"] for c in set(opening) | set(targets)}, orders={},
                budget=None, exhausted=[], last=39, halt="", preview=None)


def limit_price(quote, side):
    ref = number(quote["ref"], True)
    price = number(quote["close"], True)
    if side > 0:
        return math.floor(min(ref * 1.095, price * 1.01) * 100 + 1e-8) / 100.
    return math.ceil(max(ref * .905, price * .99) * 100 - 1e-8) / 100.


def reserve(gross):
    return gross * 1.00152 + max(5., gross * .0003)


def allocate(state, quotes, cash):
    values = {c: state["positions"].get(c, 0) * quotes[c]["close"] for c in state["targets"]}
    held = math.fsum(values.values())
    nav = cash + held
    if state["refill"]:
        gaps = {c: max(0., nav / 5 - v) for c, v in values.items()}
        total = math.fsum(gaps.values())
        scale = min(1., cash / total) if total else 0.
        return {c: v * scale for c, v in gaps.items()}
    names = sorted(set(values) - set(state["opening"]))
    amount = max(0., nav * state["exposure"] - held)
    slot = amount / len(names)
    prices = {c: limit_price(quotes[c], 1) for c in names}
    floor_cents = {c: math.ceil(reserve(prices[c] * 100) * 102 + 1e-6) for c in names}
    budget = dict.fromkeys(names, slot)
    if all(quotes[c]["volume"] > 0 for c in names) and sum(floor_cents.values()) / 100 <= amount:
        for i, code in enumerate(sorted(names, key=floor_cents.get, reverse=True)):
            budget[code] = max(floor_cents[code] / 100, amount / (len(names) - i))
            amount -= budget[code]
    return {c: min(v, nav * .25) for c, v in budget.items()}


def outstanding(state):
    return {k: o for k, o in state["orders"].items() if o["final"] != o["filled"]}


def start_buy(state):
    return 60 if set(state["opening"]) - set(state["targets"]) else 41


def propose(state, minute, quotes, cash, sellable):
    """minute is the END label of the next execution bar. Quotes end at minute - 2."""
    require(not state["halt"] and 40 <= minute <= 99, "停止申报或超时")
    if minute <= state["last"]:
        return []
    state["last"] = minute
    pending = outstanding(state)
    targets = set(state["targets"])
    selling = set(state["opening"]) - targets
    unsold = selling & set(state["positions"])
    start = start_buy(state)
    if unsold and minute < (60 if targets else 100):
        side = -1
        names = unsold - {o["code"] for o in pending.values()}
    elif not unsold and not pending and start <= minute < start + 20:
        side = 1
        names = targets if state["refill"] else targets - set(state["opening"])
        if not names:
            return []
        if minute == start:
            state["budget"] = allocate(state, quotes, number(cash))
        if state["budget"] is None:
            return []  # Never recreate a missed opening budget later.
    else:
        return []
    requests = []
    for code in sorted(names):
        if code in state["exhausted"] or any(
                o["code"] == code and o["filled"] < o["qty"] and o["start"] + 5 >= minute
                for o in state["orders"].values()):
            continue
        q = quotes[code]
        require(q["ref"] == state["refs"][code], "参考价变动 " + code)
        volume = number(q["volume"])
        if not volume:
            continue
        price = limit_price(q, side)
        if side > 0:
            slot = state["budget"][code]
            need = int(min(slot / 1.00182, (slot - 5) / 1.00152) / price / 100) * 100
            if need <= 0:
                state["exhausted"].append(code)
                continue
        else:
            need = min(sellable.get(code, 0), state["positions"][code])
        capacity = int(volume * .01)
        qty = need if capacity >= need else capacity // 100 * 100
        if qty > 0:
            require(not q.get("outside"), "申报用量额与价格不符 " + code)
            key = "I" + state["day"] + ("%02d" % minute) + code
            requests.append(dict(key=key, code=code, side=side, qty=qty, limit=price, start=minute,
                                 filled=0, final=None, system="", cancel=False, deals={}))
    if side > 0:
        require(sum(reserve(o["qty"] * o["limit"]) for o in requests) <= cash + 1e-5, "可用资金不足")
    return requests


def trade(state, order, trade_id, qty, price, fee):
    """Book only unique executions. A terminal order status never creates a fill."""
    require(trade_id and qty > 0 and int(qty) == qty, "无效成交")
    detail = [qty, number(price, True), number(fee)]
    if trade_id in order["deals"]:
        require(order["deals"][trade_id] == detail, "成交编号冲突")
        return
    code = order["code"]
    side = order["side"]
    total = order["filled"] + qty
    require(total <= order["qty"] and (order["final"] is None or total <= order["final"])
            and side * (price - order["limit"]) <= 1e-8, "成交数量或价格冲突")
    shares = state["positions"].get(code, 0) + qty * side
    require(shares >= 0, "超卖")
    if side > 0:
        state["budget"][code] -= qty * price + fee
        if state["budget"][code] < -1e-5:
            state["halt"] = "成交与费用超过预算 " + code
    if shares:
        state["positions"][code] = shares
    else:
        state["positions"].pop(code, None)
    order["deals"][trade_id] = detail
    order["filled"] = total


def terminal(order, count):
    require(order["filled"] <= count <= order["qty"] and order["final"] in (None, count), "冲突终态")
    order["final"] = count


def escape_text(value):
    return (value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#x27;"))


def paper_page(s):
    def money(value):
        return "{:,.2f}".format(value)
    def row(items):
        return "<tr>" + "".join("<td>" + escape_text(str(x)) + "</td>" for x in items) + "</tr>"
    labels = {"dip": "急跌", "jump": "急涨", "cash": "无新目标"}
    status = "需核对" if s["halt"] or s["missed"] else "本日结束" if s["done"] else "跟踪中"
    parts = ["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>原105股 · 本机模拟</title><style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f4;color:#16302f;font:15px/1.6 'Microsoft YaHei',sans-serif}
main{max-width:1100px;margin:auto;padding:24px}header{background:#133b39;color:white;padding:22px 26px;border-radius:14px}
h1{font-size:25px;margin:6px 0 0}h2{font-size:18px;margin:24px 0 8px}header b{color:#a6f3d2}
section{display:flex;flex-wrap:wrap;gap:12px;margin:12px 0}article,div{background:white;border:1px solid #dae4e2;border-radius:10px}
article{flex:1;min-width:140px;padding:12px 16px;color:#486361}strong{display:block;color:#143b39;font-size:22px}
div{overflow-x:auto}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
td{text-align:right;padding:9px 14px;white-space:nowrap;border-bottom:1px solid #e2eae7}
td:first-child{text-align:left}tr:first-child{color:#365d59;background:#e4eeeb;font-weight:600}
aside{background:#fff0d6;color:#854400;padding:10px;border-radius:8px}small{color:#57716f}
</style><body><main><header><b>原105股　/　本机模拟　/　无账户连接</b>"""]
    parts.append("<h1>{}　{} · {}</h1>剩余 {} 日　　目标 {}".format(
        s["day"], labels[s["mode"]], status, s["left"], "　".join(s["targets"]) or "无"))
    parts.append("<p>单轮模拟　起始 {:.2f} 元　/　{}</p></header><section>".format(
        s["capital"], trial_title(s)))
    orders = sorted(s["orders"].values(), key=lambda o: (o["start"], o["code"]))
    for label, value in [("模拟可用（元）", money(s["cash"])), ("模拟应收（元）", money(sum(s["due"].values()))),
                         ("今日申请（笔）", len(orders)), ("未结清（笔）", len(outstanding(s)))]:
        parts.append("<article>{}<strong>{}</strong></article>".format(label, value))
    parts.append("</section>")
    parts.append(clock_page(s["clock"]))
    if s["halt"] or s["missed"]:
        parts.append("<aside>记录有缺口　{}　漏过的分钟编号 {}</aside>".format(
            escape_text(s["halt"]), escape_text(str(s["missed"]))))
    parts.append("<h2>模拟持仓与剩余预算</h2><div><table>")
    parts.append(row(["股票", "目标", "开盘股数", "当前股数", "可卖股数", "剩余预算（元）"]))
    for c in sorted(set(s["targets"]) | set(s["opening"])):
        budgets = s["budget"] or {}
        parts.append(row([c, "是" if c in s["targets"] else "否", s["opening"].get(c, 0),
                          s["positions"].get(c, 0), s["free"].get(c, 0), money(budgets[c]) if c in budgets else "—"]))
    parts.append("</table></div><h2>本日模拟申请</h2><div><table>")
    parts.append(row(["时间", "股票", "方向", "限价", "申请股数", "成交股数", "费用", "状态", "盘口"]))
    for o in orders:
        when = stamp(s["day"], o["start"]-1)
        flag = o["price_check"]["status"]
        book = {"time": "异时", "unknown": "未知", "ok": "同分钟"}.get(flag, "待查")
        if flag == "ok" and "depth_check" not in o:
            book += "·缺五档"
        if "depth_check" in o:
            depth = o["depth_check"]
            book = "按手 " + depth["if_lots"] + " / 按股 " + depth["if_shares"]
        settled = o["final"] is not None
        progress = "足额" if o["filled"] == o["qty"] else "余单结束" if settled else "等待"
        parts.append(row([when[8:10]+":"+when[10:12], o["code"], "买" if o["side"] == 1 else "卖",
                          money(o["limit"]), o["qty"], o["filled"], money(o["fees"]), progress, book]))
    parts.append("</table></div>")
    parts.append("<p><small>仅模拟。可用余额不含持仓市值。在途预算未从现金扣除。"
                 "按已结束的分钟线延后两根确认，盘口不参与撮合。请刷新本地页面查看更新。</small></p>")
    parts.append("</main></body></html>")
    return "".join(parts)


def sell_rate(day):
    # Historical model convention. This is not a broker fee quote.
    return .001 if day < "20230828" else SELL_EXTRA


def save(state):
    state["settled"] = finished(state)
    path = path_for(state["day"])
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)
    # The JSON is authoritative. A viewer holding the HTML open must not invalidate the paper journal.
    page = path[:-5] + ".html"
    try:
        with open(page + ".tmp", "w", encoding="utf-8") as f:
            f.write(paper_page(state))
        os.replace(page + ".tmp", page)
    except Exception as exc:
        _log("模拟账本已保存，结果页未更新 " + str(exc))


def same_window(day, minute, now):
    return now.strftime("%Y%m%d%H%M") == stamp(day, minute - 1)[:12]


def stamp(day, minute):
    clock = 570 + minute
    return day + "%02d%02d00" % (clock // 60, clock % 60)


def bars(C, codes, period, start, end, subscribe):
    return C.get_market_data_ex([], [symbol(c) for c in codes], period=period, start_time=start,
                                end_time=end, count=-1, dividend_type="none", fill_data=False,
                                subscribe=subscribe)


def previous_dates(C, day):
    dates = [str(x) for x in C.get_trading_dates(symbol(ETF), "", day, 21, "1d")]
    require(len(dates) == 21 and dates[-1] == day and dates[0] >= "20200101"
            and dates == sorted(set(dates)) and all(len(d) == 8 and d.isdigit() for d in dates), "交易日历未更新")
    return dates[:-1]


def time_label(day, value):
    return day+"%02d%02d00" % (value//60, value % 60)


def reduce_prior(frame, dates):
    # Only summaries of completed sessions are retained. No forward adjustment.
    expected = list(range(571, 691)) + list(range(781, 901))
    labels = [str(v) for v in frame.index]
    if not labels:
        return dict(status="missing")
    daily = {d: [] for d in dates}
    for key in labels:
        if key[:8] not in daily:
            return dict(status="conflict")
        daily[key[:8]].append(key)
    if labels != sorted(set(labels)):
        return dict(status="conflict")
    rows = []
    offset = 0
    complete = True
    for d in dates:
        values = daily[d]
        grid = [time_label(d, v) for v in expected]
        with_open = [time_label(d, 570)] + grid
        valid_grid = values == grid or values == with_open
        if not valid_grid:
            if set(values) - set(with_open):
                return dict(status="conflict")
            complete = False
        rows.append(dict(day=d, count=len(values), grid=valid_grid, ten_volume=None,
                         ten=None, close=None, low=None, high=None))
        offset += len(values)
    require(offset == len(labels), "历史分时行数不符")
    lookup = {r["day"]: r for r in rows}
    seen = 0
    for key, bar in zip(labels, frame.itertuples()):
        seen += 1
        r = lookup[key[:8]]
        low = number(bar.low, True)
        high = number(bar.high, True)
        close = number(bar.close, True)
        require(low <= close <= high, "历史分钟价格矛盾")
        r["low"] = min(low, r["low"]) if r["low"] is not None else low
        r["high"] = max(high, r["high"]) if r["high"] is not None else high
        if key[8:] == "100000":
            r["ten_volume"] = number(bar.volume)
            if not r["ten_volume"]:
                complete = False
            r["ten"] = close
        if key[8:] == "150000":
            r["close"] = close
    require(seen == len(labels), "历史分钟数据不全")
    return dict(status="ok" if complete else "missing", rows=rows)


def prepare_clock(C, day):
    # One optional local history read, outside the decision window. No download or subscription.
    begin = observed_at()
    now = begin.strftime("%Y%m%d%H%M")
    if not day+"0935" <= now < day+"1000":
        return
    try:
        folder = os.path.dirname(path_for(day))
        if any(len(k) == 13 and k.endswith(".json") and k[:8].isdigit() for k in os.listdir(folder)):
            return
        dates = previous_dates(C, day)[-11:]
        if observed_at().strftime("%Y%m%d%H%M") >= day+"1000":
            info = dict(status="late")
        else:
            frames = bars(C, [ETF], "1m", dates[0]+"093000", dates[-1]+"150000", False)
            frame = frames.get(symbol(ETF))
            if frame is None:
                info = dict(status="missing")
            else:
                try:
                    info = reduce_prior(frame, dates)
                except Exception:
                    info = dict(status="conflict")
    except Exception as exc:
        info = dict(status="unavailable", kind=type(exc).__name__)
    end = observed_at()
    if end < begin or end.strftime("%Y%m%d%H%M") >= day+"1000":
        info = dict(status="late")
    info.update(day=day, start=begin.isoformat(), end=end.isoformat())
    _RUNTIME["clock_input"] = info


def daily_bounds(df):
    try:
        return [[number(x.low, True), number(x.high, True)] for x in df.itertuples()][-11:]
    except Exception:
        return []


def allowed_directions(ratios, j, low, high, ref):
    long_base = product(ratios[j-9:j])
    possible = {0}
    if long_base*(low/ref)-1 <= -.04+1e-12:
        possible.add(11)
    if long_base*(high/ref)-1 >= -.04-1e-12 and product(ratios[j-2:j])*(high/ref)-1 >= .025-1e-12:
        possible.add(2)
    return possible


def clock_seed(dates, history, bounds, info):
    full = list(range(12))
    conflict = ("none", full, "conflict", [], [])
    if info["status"] == "conflict":
        return conflict
    if not bounds:
        return "none", full, "no_daily", [], []
    if len(bounds) != 11 or len(dates) != 20 or dates != sorted(set(dates)) or len(history) != 20:
        return conflict
    rows = info.get("rows", [])
    if rows and ([r["day"] for r in rows] != dates[-11:] or info["status"] not in ("ok", "missing")):
        return conflict
    if info["status"] == "ok" and len(rows) != 11:
        return conflict
    ratios = [bar[0]/bar[1] for bar in history]
    allowed = {0}
    needed = []
    used = []
    for i, bound in enumerate(bounds):
        j = i+9
        low = bound[0]
        high = bound[1]
        ref = history[j][1]
        close = history[j][0]
        if not (.88 < low/ref <= close/ref <= high/ref < 1.12):
            return conflict
        possible = allowed_directions(ratios, j, low, high, ref)
        relevant = max(possible) > 10-i
        if relevant:
            needed.append(dates[j])
        if rows:
            r = rows[i]
            if (r["low"] is not None and (r["low"] < low or r["high"] > high)
                    or r["close"] is not None and r["close"] != close):
                return conflict
            if r["grid"] and (r["low"] != low or r["high"] != high or r["close"] != close):
                return conflict
            valid = r["grid"] and r["ten_volume"] is not None and r["ten_volume"] > 0
            if valid and (r["ten"] is None or not low <= r["ten"] <= high):
                return conflict
            if info["status"] == "ok" and not valid:
                return conflict
            if relevant and valid:
                possible = allowed_directions(ratios, j, r["ten"], r["ten"], ref)
                used.append(dates[j])
        allowed = {v-1 for v in allowed if v} | possible
    source = "ten" if info["status"] == "ok" else ("mixed" if used else "daily")
    return source, sorted(allowed), info["status"], needed, used


def shift_clock(values, trigger):
    reset = {"cash": 0, "dip": 11, "jump": 2}[trigger]
    return sorted({n-1 if n else reset for n in values})


def clock_step(before, plain, trigger, fresh):
    hit = fresh and before == [0]
    baseline = fresh and plain == [0]
    return dict(before=before, after=shift_clock(before, trigger), plain_before=plain,
                plain_after=shift_clock(plain, trigger), potential=trigger, fresh=fresh,
                conditional=hit, plain=baseline)


def decision_clock(old, state, dates, history, bounds):
    day = state["day"]
    trigger = "cash"
    if state["eligible"]:
        if state["long_move"] < -.04:
            trigger = "dip"
        elif state["short_move"] > .025:
            trigger = "jump"
    if old:
        past = old["clock"]
        root = past["origin"]
        before = past["after"]
        plain = past["plain_after"]
        first = past["first"]
        revision = past["revision"]
        if not revision:
            if dates != old["dates"][1:]+[old["day"]] or any(
                    [list(x) for x in history[c][:-1]] != old["prior"][c][1:] for c in CODES):
                revision = day
    else:
        info = _RUNTIME.get("clock_input", {})
        if info.get("day") != day:
            info = dict(day=day, status="not_read")
        seed = clock_seed(dates, history[ETF], bounds, info)
        before = seed[1]
        plain = list(range(12))
        root = dict(day=day, source=seed[0], reason=seed[2], initial=before, bounds=bounds,
                    minute=info, needed=seed[3], used=seed[4])
        first = None
        revision = None
    # 参考日历可在等待或退出时继续产生信号，不能给本轮增添第二个开仓日。
    fresh = not first and not revision and before == [0] and trigger != "cash"
    clock = clock_step(before, plain, trigger, fresh)
    require(set(clock["after"]) <= set(clock["plain_after"]), "新账计时不一致")
    if fresh:
        require(state["mode"] == trigger and len(state["targets"]) == 5, "首次确认时不足五只合格股")
        first = day
    clock.update(origin=root, first=first, revision=revision, qualified=clock["conditional"] and not revision,
                 reserve_unit="fen")
    return clock


def apply_round(state, old):
    first = state["clock"]["first"]
    if not first:
        require(not state["opening"] and not state["due"] and not state["locks"], "等待期有持仓或应收")
        state.update(phase="wait", mode="cash", targets=[], left=0, confirmed=False, exposure=1.,
                     refill=False, refs={})
    elif first == state["day"] or (old and old["left"]):
        require(state["left"] in state["clock"]["after"] and len(state["targets"]) == 5, "首轮计时不符")
        state["phase"] = "hold"
    else:
        require(state["mode"] == "cash" and not state["targets"] and not state["refill"], "到期只允许退出")
        state["phase"] = "exit"


def finished(s):
    return (s["phase"] == "exit" and s["done"] and not s["positions"] and not s["locks"]
            and not s["due"] and not outstanding(s) and not s["halt"] and not s["missed"])


def trial_title(s):
    if s["settled"]:
        return "首轮已结清，不再开仓　模拟净额 {:+,.2f} 元".format(s["cash"]-s["capital"])
    if s["phase"] == "exit":
        return "到期只卖，等待卖完或收款"
    if s["phase"] == "hold":
        return "首轮持有期，最后一日结束后仍须跟踪结清"
    return "等待首次共同新轮，保持空仓"


def clock_page(clock):
    origin = clock["origin"]
    label = {"ten": "分钟完整", "mixed": "逐日结合十点与日高低",
             "daily": "前11日高低价", "none": "不限制初值"}[origin["source"]]
    detail = ""
    if origin["source"] != "none":
        missing = [d for d in origin["needed"] if d not in origin["used"]]
        detail = ("<p>首日相关日期 "+str(len(origin["needed"]))+" 天，已核十点 "+
                  str(len(origin["used"]))+" 天。仅按日高低保留可能性的相关日期　"+
                  escape_text("、".join(missing) or "无")+"</p>")
    reasons = {"not_read": "预热未读取", "late": "读取超时", "no_daily": "缺日高低",
               "missing": "历史分钟不全", "unavailable": "历史读取不可用", "conflict": "资料有冲突", "ok": ""}
    reason = reasons[origin["reason"]]
    if clock["revision"]:
        status = "历史出现修订，计时需重核"
    elif clock["qualified"]:
        status = "共同新轮（以输入核实为前提）"
    elif clock["first"]:
        status = "已参加首轮，后续触发不续开"
    elif clock["potential"] != "cash":
        status = "方向触发但计时尚未确认，保持空仓"
    else:
        status = "今日未触发新信号"
    text = escape_text("、".join(str(v) for v in clock["before"]))
    return ("<h2>启动计时 · "+status+"</h2><p>首日 "+escape_text(origin["day"])+"　"+label+
            ("（"+reason+"）" if reason else "")+"　今日开始可能剩余 "+text+" 日</p>"+detail+
            "<p><small>首次共同新轮 "+escape_text(clock["first"] or "尚无")+
            "　以上为参考日历，当前仅模拟一次完整首轮。</small></p>")


def history_at(C, day):
    dates = previous_dates(C, day)
    daily = bars(C, CODES, "1d", dates[0], dates[-1], False)
    history = {}
    for code in CODES:
        df = daily[symbol(code)]
        require([str(x)[:8] for x in df.index] == dates, "日线缺失或错位 " + code)
        history[code] = [(float(r.close), float(r.preClose), float(r.amount)) for r in df.itertuples()]
    return dates, history, daily_bounds(daily[symbol(ETF)])


def quote_from(row, ref):
    volume = number(row["volume"])
    amount = number(row["amount"])
    close = number(row["close"], True)
    outside = False
    if volume:
        low = number(row["low"], True)
        high = number(row["high"], True)
        # Distinguish lots from shares by magnitude. Keep price consistency as a separate check.
        candidates = [n for n in (volume, volume * 100) if low / 2 <= amount / n <= high * 2]
        require(low <= close <= high and len(candidates) == 1, "请核对成交量单位和成交额")
        volume = candidates[0]
        outside = not low - .011 <= amount / volume <= high + .011
    else:
        require(amount == 0, "零量非零成交额")
    return dict(close=close, volume=volume, amount=amount, ref=number(ref, True), outside=outside)


def book_cents(value):
    require(not isinstance(value, bool), "价格类型异常")
    x = number(value) * 100
    require(abs(x - round(x)) < 1e-6, "价格不是整分")
    return int(round(x))


def best_price(tick, side):
    prices = tick[side + "Price"]
    sizes = tick[side + "Vol"]
    require(isinstance(prices, (list, tuple)) and isinstance(sizes, (list, tuple))
            and len(prices) == len(sizes) > 0, "盘口字段缺失")
    price = book_cents(prices[0])
    size = number(sizes[0])
    require((price > 0) == (size > 0), "首档量价冲突")
    if not price:
        require(not any(number(x) for x in list(prices) + list(sizes)), "首档空但有后档")
    return price


def book_row(tick, quote, end, side):
    # A missing field must never silently turn into an empty book.
    require(side in (1, -1), "方向不符")
    label = tick["timetag"]
    when = datetime.datetime.strptime(label, "%Y%m%d %H:%M:%S")
    require(when.strftime("%Y%m%d %H:%M:%S") == label, "盘口时间格式不符")
    ask = best_price(tick, "ask")
    bid = best_price(tick, "bid")
    require(not (bid and ask) or bid < ask, "盘口交叉或锁定")
    last = book_cents(tick["lastPrice"])
    ref = number(tick["lastClose"], True)
    require(ref == quote["ref"], "前收不符")
    subcent = abs(ref * 100 - round(ref * 100)) >= 1e-6
    volume = number(tick["volume"])
    require((not volume or last > 0) and (volume or not quote["volume"]), "当日成交冲突")
    sources = [("ask", ask), ("bid", bid)]
    if side < 0:
        sources.reverse()
    selected = next((x for x in sources if x[1]), None)
    if selected is None:
        selected = ("last", last) if volume else ("ref", book_cents(ref))
    base = selected[1]
    limit = book_cents(limit_price(quote, side))
    if side > 0:
        edge = max(base + 10, (base * 102 + 50) // 100)
    else:
        edge = max(1, min(base - 10, (base * 98 + 50) // 100))
    item = dict(timetag=label, lag=(end - when).total_seconds(), ask=ask, bid=bid, last=last,
                reference_yuan=ref, subcent_reference=subcent,
                volume=volume, source=selected[0], base=base, limit=limit, minute_volume=quote["volume"])
    if when > end or when.strftime("%Y%m%d%H%M") != end.strftime("%Y%m%d%H%M"):
        item["status"] = "time"
    else:
        item.update(status="ok", edge=edge, margin=(edge - limit) * side)
    return item


def depth_levels(tick, side):
    name = "ask" if side > 0 else "bid"
    prices = tick[name + "Price"]
    sizes = tick[name + "Vol"]
    require(len(prices) == len(sizes) >= 5, "不足五档")
    levels = []
    for i in range(5):
        price = book_cents(prices[i])
        size = number(sizes[i])
        require(not isinstance(sizes[i], bool) and size.is_integer() and size < 2**53, "档位数量未核实")
        require((price > 0) == (size > 0), "档位量价冲突")
        if i and price:
            previous = levels[-1][0]
            require(previous and side * (price - previous) > 0, "档位缺失或乱序")
        levels.append([price, int(size)])
    return dict(side=side, levels=levels)


def depth_check(row, first, qty):
    # Keep the original limit and size even when the minute bar is revised.
    if row.get("status") != "ok" or first.get("status") != "ok":
        return None
    depth = row.get("depth")
    if not depth or not first.get("depth") or first["depth"]["side"] != depth["side"]:
        return None
    if row["reference_yuan"] != first["reference_yuan"] or row["timetag"][:8] != first["timetag"][:8]:
        return None
    side = depth["side"]
    limit = first["limit"]
    margin = (row["edge"] - limit) * side
    levels = depth["levels"]
    total = 0
    as_lots = 0
    as_shares = 0
    for i, pair in enumerate(levels):
        if not pair[0] or (pair[0] - limit) * side > 0:
            break
        total += pair[1]
        if not as_lots and 0 < qty <= total * 100:
            as_lots = i + 1
        if not as_shares and 0 < qty <= total:
            as_shares = i + 1
    status = "ok"
    if not qty:
        status = "zero"
    elif margin < 0:
        status = "outside"
    elif not levels[0][0]:
        status = "empty"
    elif not total:
        status = "unreachable"
    return dict(limit=limit, qty=qty, margin=margin, status=status, top=levels[0][1], total=total,
                lots=as_lots if status == "ok" else 0, shares=as_shares if status == "ok" else 0)


def depth_label(result, unit):
    if result["status"] != "ok":
        return {"zero": "零股", "outside": "越界", "empty": "无对手盘",
                "unreachable": "未触价"}[result["status"]]
    level = result[unit]
    if not level:
        return "五档不足"
    return "首档够量" if level == 1 else "需第{}档".format(level)


def observe_books(state, ticks, quotes, end, requests):
    # A pending simulation can still observe the current quote. No new market request.
    targets = set(state["targets"])
    books = {}
    for code, q in quotes.items():
        side = 1 if code in targets else -1
        try:
            tick = ticks[symbol(code)]
            row = book_row(tick, q, end, side)
        except Exception as exc:
            row = dict(status="unknown", error=str(exc))
        row["side"] = side
        if row["status"] == "ok":
            try:
                row["depth"] = depth_levels(tick, side)
            except Exception as exc:
                row["depth_error"] = str(exc)
        books[code] = row
    for o in requests:
        row = books[o["code"]]
        require(row["side"] == o["side"], "模拟意图与盘口方向不符")
        o["price_check"] = {k: v for k, v in row.items() if k != "depth"}
        if row["status"] == "ok" and "depth" in row:
            require(row["limit"] == book_cents(o["limit"]), "模拟限价不符")
            check = depth_check(row, row, o["qty"])
            check.update(if_lots=depth_label(check, "lots"), if_shares=depth_label(check, "shares"))
            o["depth_check"] = check
    return books


def path_for(day):
    folder = os.path.join(os.path.expanduser("~"), NAME, MODE)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, day + ".json")


def load_last(day):
    folder = os.path.dirname(path_for(day))
    days = sorted(x[:8] for x in os.listdir(folder) if len(x) == 13 and x.endswith(".json") and x[:8].isdigit())
    if not days:
        return None
    require(days[-1] <= day, "日期早于模拟账本")
    with open(path_for(days[-1]), "r", encoding="utf-8") as f:
        state = json.load(f)
    require("clock" in state and state["run"] == MODE == "PAPER" and state["day"] == days[-1]
            and state["capital"] == INITIAL_CASH and state["sell_extra"] == sell_rate(state["day"]), "模拟账本或参数不一致")
    require(state["phase"] in ("wait", "hold", "exit") and state["settled"] is finished(state),
            "单轮模拟结清状态不符")
    return state


def carry(old, day, history, quotes):
    cash = INITIAL_CASH if not old else old["cash"]
    positions = dict(old["positions"]) if old else {}
    due = dict(old["due"]) if old else {}
    locks = {c: v for c, v in (old or {}).get("locks", {}).items() if v[0] > day}
    events = {}
    for code, count in positions.items():
        ref = quotes[code]["ref"]
        action = ACTIONS.get((day, code))
        if not action:
            require(abs(ref-history[code][-1][0]) < .00001, "持股参考价变化，请核实权益 " + code)
            continue
        require(len(action) == 6 and action[0] == count and abs(action[1]-ref) < .00001,
                "权益股数或参考价不符 " + code)
        extra = action[2]
        listing = action[3]
        dividend = number(action[4])
        paid = action[5]
        require(type(extra) is int and extra >= 0 and code not in locks, "新增股数不明 " + code)
        if extra:
            require(len(listing) == 8 and listing.isdigit() and listing >= day, "新增股上市日不明")
            positions[code] += extra
            if listing > day:
                locks[code] = [listing, extra]
        if dividend:
            require(len(paid) == 8 and paid.isdigit() and paid >= day, "现金入账日不明")
            due[paid] = due.get(paid, 0.) + dividend
        events[code] = list(action)
    for paid in sorted(list(due)):
        if paid <= day:
            cash += due.pop(paid)
    free = {code: n-locks.get(code, ["", 0])[1] for code, n in positions.items()}
    require(all(n >= 0 for n in free.values()), "锁定数量超过模拟持仓")
    return dict(cash=cash, free=free, positions=positions, due=due, locks=locks, actions=events)


def observed_at():
    return datetime.datetime.now()


def minute_data(C, names, day, end):
    label = stamp(day, end)
    frames = bars(C, names, "1m", label, label, True)
    ticks = C.get_full_tick([symbol(c) for c in names])
    quotes = {}
    for code in names:
        key = symbol(code)
        frame = frames[key]
        require(len(frame) == 1 and str(frame.index[0]) == label, "缺少指定分钟 " + code + " " + label)
        row = frame.iloc[0]
        q = quote_from(row, ticks[key]["lastClose"])
        q["high"] = number(row["high"], True) if q["volume"] else 0.
        q["low"] = number(row["low"], True) if q["volume"] else 0.
        quotes[code] = q
    return quotes, ticks


def active(state):
    if outstanding(state):
        return True
    last = state["last"]
    targets = set(state["targets"])
    if set(state["positions"]) - targets:
        return last < (59 if targets else 99)
    start = start_buy(state)
    buy = targets if state["refill"] else targets - set(state["opening"])
    return bool(buy - set(state["exhausted"]) and last < start+19
                and (last < start or state["budget"] is not None))


def open_day(C, old, day):
    begin = observed_at()
    daily = history_at(C, day)
    dates = daily[0]
    history = daily[1]
    if old:
        require(not old["settled"], "本轮已结清，不再开仓")
        require(old["done"] and not old["halt"] and not old["missed"] and not outstanding(old),
                "上日模拟未结束或有漏窗")
        require(old["day"] == dates[-1], "日历中断，不能接续原模拟账本")
    quotes = minute_data(C, CODES, day, 30)[0]
    ledger = carry(old, day, history, quotes)
    state = new_day(old, day, dates, history, quotes, ledger["positions"])
    state.update(ledger)
    state["clock"] = decision_clock(old, state, dates, history, daily[2])
    apply_round(state, old)
    end = observed_at()
    require(begin <= end and day+"1002" <= begin.strftime("%Y%m%d%H%M")
            and end.strftime("%Y%m%d%H%M") < day+"1005", "十点决策越过模拟时窗")
    state.update(run=MODE, capital=INITIAL_CASH, sell_extra=sell_rate(day), dates=dates, prior=history,
                 decision_start=begin.isoformat(), captured=end.isoformat(), snapshot=quotes,
                 initial=state["cash"], evidence={}, missed=[], done=False)
    state["done"] = not active(state)
    save(state)
    _log("{} 仅模拟 {} 目标{} 可用{:.2f} 持有{}".format(
        day, state["mode"], state["targets"], state["cash"], state["positions"]))
    return state


def consume(state, o, q, label):
    # Only a completed execution bar, never the bar in which the decision was made.
    require(o["last_bar"] + 1 == label and o["start"] <= label <= o["start"] + 10, "模拟逐根记录中断")
    o["last_bar"] = label
    code = o["code"]
    side = o["side"]
    left = o["qty"] - o["filled"]
    price = q["high"] if side > 0 else q["low"]
    flat = q["high"] == q["low"] and abs(q["close"]/q["ref"]-1) > .045
    capacity = int(q["volume"]*.01)
    n = left if capacity >= left else capacity//100*100
    if n and not q["outside"] and not flat and side*(price-o["limit"]) <= 1e-9:
        gross = o["gross"] + n*price
        total = max(5., gross*.0003) + gross*(.00152 + (state["sell_extra"] if side < 0 else 0.))
        fee = total - o["fees"]
        if side < 0:
            require(n <= state["free"][code], "卖出超过模拟可用股数")
            state["free"][code] -= n
        trade(state, o, str(label), n, price, fee)
        state["cash"] -= n*price*side + fee
        require(state["cash"] >= -1e-5, "模拟资金不足")
        o["gross"] = gross
        o["fees"] = total
    if label == o["start"] and o["filled"] < o["qty"]:
        o["cancel"] = True
    if o["filled"] == o["qty"] or label == o["start"]+10:
        terminal(o, o["filled"])
        o["closed"] = label+2


def step(C, state, minute):
    if state["done"] or state["halt"] or minute <= state["last"]:
        return
    day = state["day"]
    if minute > state["last"] + 1:
        state["missed"].append([state["last"]+1, minute-1])
    label = minute-2
    pending = [o for o in outstanding(state).values() if o["start"] <= label]
    if any(o["last_bar"] + 1 != label for o in pending):
        state["halt"] = "漏读模拟撮合分钟，不补记成交"
        save(state)
        return
    if minute > 99 and not pending:
        state["last"] = minute
        state["done"] = not active(state)
        save(state)
        return
    if not pending and minute < start_buy(state) and not (set(state["positions"]) - set(state["targets"])):
        state["last"] = minute
        save(state)
        return
    began = observed_at()
    require(same_window(day, minute, began), "模拟取价已过窗口")
    data = minute_data(C, sorted(state["refs"]), day, label)
    quotes = data[0]
    ticks = data[1]
    ended = observed_at()
    require(ended >= began and same_window(day, minute, ended), "模拟取价跨分钟")
    for code, q in quotes.items():
        require(q["ref"] == state["refs"][code], "模拟前收有变化 " + code)
    for o in pending:
        consume(state, o, quotes[o["code"]], label)
    requests = []
    if minute <= 99 and not state["halt"]:
        requests = propose(state, minute, quotes, state["cash"], state["free"])
    else:
        state["last"] = minute
    books = observe_books(state, ticks, quotes, ended, requests)
    for o in requests:
        require(o["key"] not in state["orders"], "重复模拟意图")
        o.update(last_bar=minute-1, gross=0., fees=0., closed=None)
        state["orders"][o["key"]] = o
    checked = observed_at()
    require(checked >= ended and same_window(day, minute, checked), "模拟决定跨分钟")
    state["evidence"][str(minute)] = dict(label=stamp(day, label), quotes=quotes, books=books, at=checked.isoformat(),
                                          start=began.isoformat(), end=ended.isoformat(),
                                          cash=state["cash"], positions=state["positions"].copy(),
                                          issued=[o["key"] for o in requests], examined=[o["key"] for o in pending])
    state["done"] = not active(state)
    save(state)
    if requests or pending:
        _log("{} 仅模拟 新意图{}笔 在途{}笔 可用{:.2f} 持仓{}".format(
            minute, len(requests), len(outstanding(state)), state["cash"], state["positions"]))
    if state["halt"]:
        _log(state["halt"])


def cycle(C, now):
    if C.do_back_test or not C.is_last_bar() or now.weekday() >= 5:
        return
    day = now.strftime("%Y%m%d")
    minute = now.hour*60 + now.minute - 569
    if not 6 <= minute <= 121 or _RUNTIME.get("done") == day:
        return
    if _RUNTIME.get("checked") != day:
        saved = load_last(day)
        if saved and saved["settled"]:
            _RUNTIME["done"] = day
            _log(trial_title(saved))
            return
        _RUNTIME["checked"] = day
    if _RUNTIME.get("warm") != day and minute <= 33:
        bars(C, CODES, "1m", day+"093000", stamp(day, minute-1), True)
        _RUNTIME["warm"] = day
        if minute < 31:
            prepare_clock(C, day)
    if minute < 33 or _RUNTIME.get("seen") == (day, minute):
        return
    state = load_last(day)
    if not state or state["day"] != day:
        require(minute <= 35, "错过十点计算时窗，不补建模拟记录")
        state = open_day(C, state, day)
    if minute >= 40:
        step(C, state, minute)
    _RUNTIME["seen"] = (day, minute)
    if state["done"] or state["halt"]:
        _RUNTIME["done"] = day
        _log("{} 模拟结束 可用{:.2f} 持有{} 应收{} 漏窗{} {}".format(
            day, state["cash"], state["positions"], state["due"], state["missed"], state["halt"]))


def pulse_timer(ContextInfo):
    if not _LOCK.acquire(False):
        return
    try:
        cycle(ContextInfo, observed_at())
        _RUNTIME.pop("error", None)
    except Exception as exc:
        message = str(exc)
        if _RUNTIME.get("error") != message:
            _log("模拟未继续 " + message)
            _RUNTIME["error"] = message
    finally:
        _LOCK.release()


def init(ContextInfo):
    require(MODE == "PAPER" and not ContextInfo.do_back_test, "仅用于运行时模拟")
    require(type(CAPITAL_FEN) is int and CAPITAL_FEN > 0, "模拟金额应为正整数分")
    number(INITIAL_CASH, True)
    number(SELL_EXTRA)
    _RUNTIME.clear()
    ContextInfo.run_time("pulse_timer", "3nSecond", "2020-01-02 09:00:00", "SH")
    _log("已注册只读模拟定时器。仅取行情和记录本机模拟资金，不连接账户。")


def handlebar(ContextInfo):
    pass


def check():
    require(MODE == "PAPER" and len(STOCKS) == 105 and STOCKS == sorted(set(STOCKS)), "模式或名单不符")
    require(stamp("20260203", 39) == "20260203100900", "分钟编号")
    state = dict(cash=50000., positions={}, free={}, budget={"000001": 10000.}, halt="")
    order = dict(code="000001", side=1, start=41, limit=10.1, qty=200, filled=0, fees=0., gross=0.,
                 last_bar=40, deals={}, final=None, cancel=False)
    quote = dict(high=10., low=9.98, volume=10000, outside=False, close=10., ref=10.)
    consume(state, order, quote, 41)
    require(order["cancel"] and order["final"] is None and state["positions"]["000001"] == 100, "分批模拟")
    consume(state, order, quote, 42)
    require(order["closed"] == 44 and abs(state["cash"]-47991.96) < 1e-6, "模拟费用")
    dates = ["202603%02d" % i for i in range(1, 21)]
    initial = clock_seed(dates, [(10., 10., 2e8)]*20, [[9.9, 10.1]]*11, dict(status="missing"))
    require(initial[0] == "daily" and initial[1] == [0], "启动历史")
    rows = [dict(day=d, count=0, grid=False, ten_volume=None, ten=None,
                 low=None, high=None, close=None) for d in dates[-11:]]
    rows[-1].update(count=241, grid=True, ten_volume=100, ten=10., low=9.9, high=10.3, close=10.)
    bounds = [[9.9, 10.1]]*10+[[9.9, 10.3]]
    mixed = clock_seed(dates, [(10., 10., 2e8)]*20, bounds, dict(status="missing", rows=rows))
    require(mixed[0] == "mixed" and mixed[1] == [0] and mixed[4] == dates[-1:], "逐日计时")
    c = clock_step([0], list(range(12)), "jump", True)
    require(c["conditional"] and not c["plain"] and c["after"] == [2], "新轮计时")
    test = dict(clock=dict(first=None), opening={}, due={}, locks={}, targets=["000001"], left=2)
    apply_round(test, None)
    require(test["phase"] == "wait" and not test["targets"] and not test["left"], "计时未知应空仓")
    test.update(clock=dict(first="20260203"), day="20260206", positions={}, done=True,
                orders={}, halt="", missed=[], due={"20260209": 8.})
    apply_round(test, dict(left=0))
    require(not finished(test), "应收未结清")
    test["due"].clear()
    require(finished(test), "应结束单轮")
    _log("自检通过，原105与510300，仅首个确认轮次，本机模拟，未调用行情接口。")


if __name__ == "__main__" and "--check" in getattr(sys, "argv", []):
    check()
