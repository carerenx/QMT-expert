# -*- coding: utf-8 -*-
# 离线自检 python Stragety/MyPy-Q/QMT_宽基脉冲_v253_原105.py --check
# 国金 QMT 内置 Python，主图 510300.SH 1分钟，运行模型。默认 OBSERVE 只观察。
# 实盘仅限独立账户。另存副本配置 ACCOUNT、LIVE_CAPITAL 和 MODE="LIVE" 后在交易端运行。
# 10:00 原105股，20日成交额中位≥1亿，3<价<90，有量且绝对涨跌<9.3%。
# 510300 十日跌超4%优先取高波动五股持12日，半仓，前三日修复后第4日加仓。
# 否则三日涨超2.5%取滞后动量五股持3日。到期先卖后买，前两根量的1%，限价±1%。
# 部署、具体时间和验证见 QMT_宽基脉冲_v253_原105.md
import datetime
import hashlib
import json
import math
import os
import statistics
import sys
import threading


MODE = "OBSERVE"
ACCOUNT = ""
LIVE_CAPITAL = 0.0
OBSERVE_CAPITAL = 50000.0
CONFIRMED_SHARES = {}  # (除权日, 代码) -> (登记股数, 除权后股数, 上市日)，仅填核实过的变动
NAME = "Impulse253"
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
    elif eligible and (long_move < -.04 or short_move > .025):
        require(len(eligible) >= 5, "不足五只合格股")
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
    floors = {c: math.ceil(reserve(prices[c] * 100) * 102 + 1e-6) / 100 for c in names}
    budget = dict.fromkeys(names, slot)
    if all(quotes[c]["volume"] > 0 for c in names) and sum(floors.values()) <= amount:
        for i, code in enumerate(sorted(names, key=floors.get, reverse=True)):
            budget[code] = max(floors[code], amount / (len(names) - i))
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


def live_enabled():
    require(MODE == "LIVE" and ACCOUNT.strip() and number(LIVE_CAPITAL, True), "未配置交易账户或金额")


def query(kind):
    live_enabled()
    rows = get_trade_detail_data(ACCOUNT, "STOCK", kind)
    require(rows is not None, "查询失败 " + kind)
    return list(rows)


def balances():
    accounts = query("ACCOUNT")
    require(len(accounts) == 1, "未取得唯一账户")
    cash = number(accounts[0].m_dAvailable)
    held = {}
    free = {}
    for row in query("POSITION"):
        code = row.m_strInstrumentID
        n = int(row.m_nVolume)
        if n:
            require(code in STOCKS and code not in held and n > 0, "独立账户出现其他持仓")
            held[code] = n
            free[code] = int(row.m_nCanUseVolume)
            require(0 <= free[code] <= n, "可卖数量异常")
    return cash, held, free


def poll(state, minute):
    """Cumulative ORDER and DEAL views may be asynchronous. Do not replay missing requests."""
    known = state["orders"]
    cancel_keys = []
    seen = set()
    for row in query("ORDER"):
        key = row.m_strRemark
        require(key in known and key not in seen, "独立账户有未识别或重复委托")
        seen.add(key)
        o = known[key]
        require(row.m_strInstrumentID == o["code"] and row.m_nVolumeTotalOriginal == o["qty"]
                and abs(row.m_dLimitPrice - o["limit"]) <= 1e-6, "委托数据不符")
        label = getattr(row, "m_strOptName", "")
        require(("卖" if o["side"] > 0 else "买") not in label, "委托方向不符")
        system = str(row.m_strOrderSysID).strip()
        if system and system != "0":
            require(o["system"] in ("", system), "合同号冲突")
            o["system"] = system
        status = int(row.m_nOrderStatus)
        if status == 57:
            state["halt"] = "废单 " + key
            terminal(o, 0)
        elif status in (53, 54, 56):
            count = int(row.m_nVolumeTraded)
            require((status == 56) == (count == o["qty"]), "委托终态数量异常")
            terminal(o, count)
        elif status in (50, 55) and minute > o["start"] and o["system"] and not o["cancel"]:
            cancel_keys.append(key)
    for row in query("DEAL"):
        key = row.m_strRemark
        require(key in known, "独立账户有未知成交")
        o = known[key]
        system = str(row.m_strOrderSysID).strip()
        require(system and system != "0" and o["system"] in ("", system)
                and row.m_strInstrumentID == o["code"], "成交归属冲突")
        o["system"] = system
        fee = getattr(row, "m_dComssion", getattr(row, "m_dCommission", None))
        trade(state, o, str(row.m_strTradeID).strip(), int(row.m_nVolume),
              number(row.m_dPrice, True), number(fee))
    pending = outstanding(state)
    if any(minute >= o["start"] + 12 for o in pending.values()):
        state["halt"] = "回报超时，请查委托与成交"
    return [k for k in cancel_keys if k in pending and known[k]["filled"] < known[k]["qty"]]


def path_for(day):
    identity = MODE
    if MODE == "LIVE":
        identity += "_" + hashlib.sha256(ACCOUNT.encode("utf-8")).hexdigest()[:16]
    root = os.path.join(os.path.expanduser("~"), NAME, identity)
    os.makedirs(root, exist_ok=True)
    return os.path.join(root, day + ".json")


def load_last(day):
    path = path_for(day)
    root = os.path.dirname(path)
    dates = sorted(x[:8] for x in os.listdir(root) if len(x) == 13 and x.endswith(".json") and x[:8].isdigit())
    if not dates:
        return None
    require(dates[-1] <= day, "本机日期早于账本")
    with open(path_for(dates[-1]), "r", encoding="utf-8") as f:
        data = json.load(f)
    require(data["day"] == dates[-1] and data["run"] == MODE, "账本不符")
    if MODE == "LIVE":
        require(data["capital"] == LIVE_CAPITAL, "账户额度变化")
    return data


def save(state):
    path = path_for(state["day"])
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)


def dispatch(C, state, requests):
    live_enabled()
    for o in requests:
        require(C.is_last_bar() and not C.do_back_test and not state["halt"], "禁止历史委托")
        key = o["key"]
        require(key not in state["orders"] and o["code"] in STOCKS, "重复或未知委托")
        state["orders"][key] = o
        save(state)
        _log("送出请求 {} {} {} 股 限价 {}".format(key, o["side"], o["qty"], o["limit"]))
        passorder(23 if o["side"] > 0 else 24, 1101, ACCOUNT, symbol(o["code"]),
                  11, o["limit"], o["qty"], NAME, 1, key, C)


def stamp(day, minute):
    clock = 570 + minute
    return day + "%02d%02d00" % (clock // 60, clock % 60)


def bars(C, codes, period, start, end, subscribe):
    return C.get_market_data_ex([], [symbol(c) for c in codes], period=period, start_time=start,
                                end_time=end, count=-1, dividend_type="none", fill_data=False,
                                subscribe=subscribe)


def history_at(C, day):
    dates = [str(x) for x in C.get_trading_dates(symbol(ETF), "", day, 21, "1d")]
    require(len(dates) == 21 and dates[-1] == day and dates[0] >= "20200101", "交易日历未更新")
    dates = dates[:-1]
    daily = bars(C, CODES, "1d", dates[0], dates[-1], False)
    history = {}
    for code in CODES:
        df = daily[symbol(code)]
        require([str(x)[:8] for x in df.index] == dates, "日线缺失或错位 " + code)
        history[code] = [(float(r.close), float(r.preClose), float(r.amount)) for r in df.itertuples()]
    return dates, history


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
    return dict(close=close, volume=volume, ref=number(ref, True), outside=outside)


def snapshot(C, codes, day, minute):
    label = stamp(day, minute)
    raw = bars(C, codes, "1m", label, label, True)
    ticks = C.get_full_tick([symbol(c) for c in codes])
    result = {}
    for code in codes:
        df = raw[symbol(code)]
        require(len(df) == 1 and str(df.index[0]) == label, "缺少指定分钟 " + code + " " + label)
        result[code] = quote_from(df.iloc[0], ticks[symbol(code)]["lastClose"])
    return result


def carry_shares(old, day, opening):
    previous = old["positions"] if old else {}
    locks = {c: item for c, item in (old or {}).get("locks", {}).items() if item[0] > day}
    require(set(previous) == set(opening), "跨日持仓代码变化")
    for code, qty in previous.items():
        change = CONFIRMED_SHARES.get((day, code))
        if not change:
            require(opening[code] == qty, "跨日股数变化，核查权益和外部交易 " + code)
            continue
        before = change[0]
        after = change[1]
        first = change[2]
        require(code not in locks and before == qty and after == opening[code] and after > before
                and first >= day, "送转记录与持仓不符")
        if first > day:
            locks[code] = [first, after - before]
    return locks


def open_day(C, old, day):
    history_data = history_at(C, day)
    dates = history_data[0]
    history = history_data[1]
    quotes = snapshot(C, CODES, day, 30)
    opening = {}
    idle = 0.
    locks = {}
    if MODE == "LIVE":
        balance = balances()
        cash = balance[0]
        opening = balance[1]
        require(not query("ORDER") and not query("DEAL"), "当日非空白委托或成交记录")
        locks = carry_shares(old, day, opening)
        idle = old["idle"] if old else max(0., cash - LIVE_CAPITAL)
    if old and not old["left"] and not old["positions"] and old["day"] < dates[-1]:
        _log("观察中断，空仓从当日新信号开始")
        old = None
    state = new_day(old, day, dates, history, quotes, opening)
    state.update(run=MODE, idle=idle, locks=locks, capital=LIVE_CAPITAL if MODE == "LIVE" else OBSERVE_CAPITAL,
                 snapshot=quotes, dates=dates, prior=history, captured=datetime.datetime.now().isoformat())
    save(state)
    _log("{} 10:00 十日{:.3%} 三日{:.3%} 合格{} {} 剩{}日 目标{} 仓位上限参考{:.0%}".format(
        day, state["long_move"], state["short_move"], state["eligible"], state["mode"],
        state["left"], " ".join(state["targets"]) or "空仓", state["exposure"] if state["targets"] else 0.))
    return state


def preview(C, state, minute):
    if state["mode"] == "cash" or state["left"] not in (11, 2) or state["preview"] is not None:
        return
    if (state["mode"] == "dip" and state["left"] != 11) or minute != 41:
        return
    quotes = snapshot(C, state["targets"], state["day"], 39)
    orders = propose(state, 41, quotes, OBSERVE_CAPITAL, {})
    state["preview"] = dict(quotes=quotes, orders=orders, at=datetime.datetime.now().isoformat())
    save(state)
    _log("观察，按独立空仓试算，未下单 " + str([(o["code"], o["qty"], o["limit"]) for o in orders]))


def live_step(C, state, minute):
    live_enabled()
    try:
        for key in poll(state, minute):
            order = state["orders"][key]
            order["cancel"] = True
            save(state)
            sent = cancel(order["system"], ACCOUNT, "STOCK", C)
            _log("请求撤单 {} 返回{}，等待终态和成交".format(key, sent))
        save(state)
        if state["halt"] or minute > 99 or minute <= state["last"]:
            return
        targets = set(state["targets"])
        remaining = set(state["positions"]) - targets
        selling = remaining and minute < (60 if targets else 100)
        buying = (not remaining and not outstanding(state) and start_buy(state) <= minute < start_buy(state) + 20
                  and (state["refill"] or targets - set(state["opening"]))
                  and (minute == start_buy(state) or state["budget"] is not None))
        if not selling and not buying:
            state["last"] = minute
            save(state)
            return
        balance = balances()
        cash = balance[0]
        held = balance[1]
        free = balance[2]
        if held != state["positions"]:
            _log("持仓与明细尚未对齐，暂停本次申报")
            return
        for code, item in state.get("locks", {}).items():
            require(held.get(code, 0) >= item[1], "锁定股数不符")
            free[code] = min(free[code], held[code] - item[1])
        codes = sorted(state["refs"])
        if not codes:
            return
        quotes = snapshot(C, codes, state["day"], minute - 2)
        requests = propose(state, minute, quotes, max(0., cash - state["idle"]), free)
        if requests or minute == start_buy(state):
            state.setdefault("evidence", {})[str(minute)] = dict(
                quotes=quotes, available=cash, sellable=free, at=datetime.datetime.now().isoformat())
        save(state)
        dispatch(C, state, requests)
    except Exception as exc:
        state["halt"] = "请查柜台与本地账本 " + str(exc)
        save(state)
        raise
    finally:
        if state["halt"]:
            _log(state["halt"])


def cycle(C, now):
    if C.do_back_test or not C.is_last_bar() or now.weekday() >= 5:
        return
    day = now.strftime("%Y%m%d")
    minute = now.hour * 60 + now.minute - 570 + 1
    if not 6 <= minute <= 331 or _RUNTIME.get("done") == day:
        return
    if _RUNTIME.get("warm") != day and minute <= 33:
        bars(C, CODES, "1m", day + "093000", stamp(day, minute - 1), True)
        _RUNTIME["warm"] = day
    if minute < 33:
        return
    state = load_last(day)
    if state and state["day"] != day:
        require(not outstanding(state) and not state["halt"], "上次交易未核清，请查柜台")
    if not state or state["day"] != day:
        require(minute <= 35, "错过10:02至10:05采集窗口，未开新计划")
        state = open_day(C, state, day)
    if MODE == "OBSERVE":
        preview(C, state, minute)
        if minute >= 42 or state["mode"] == "cash" or state["preview"] is not None:
            _RUNTIME["done"] = day
    elif minute >= 40:
        if outstanding(state) or (not state["halt"] and minute <= 99 and state["last"] < minute
                                  and (set(state["opening"]) != set(state["targets"]) or state["refill"])):
            live_step(C, state, minute)
        if minute > 99 and not outstanding(state):
            _RUNTIME["done"] = day


def pulse_timer(ContextInfo):
    if not _LOCK.acquire(False):
        return
    try:
        now = datetime.datetime.now()
        if _RUNTIME.get("done") == now.strftime("%Y%m%d"):
            return
        if MODE == "LIVE":
            import msvcrt
            # Serialize models sharing the same dedicated account, including across processes.
            with open(path_for(now.strftime("%Y%m%d")) + ".lock", "a+b") as lock:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                cycle(ContextInfo, now)
        else:
            cycle(ContextInfo, now)
        _RUNTIME.pop("error", None)
    except Exception as exc:
        message = str(exc)
        if _RUNTIME.get("error") != message:
            _log("本次未继续 " + message)
            _RUNTIME["error"] = message
    finally:
        _LOCK.release()


def init(ContextInfo):
    require(MODE in ("OBSERVE", "LIVE") and not ContextInfo.do_back_test, "仅用于实时运行")
    if MODE == "LIVE":
        live_enabled()
    _RUNTIME.clear()
    ContextInfo.run_time("pulse_timer", "3nSecond", "2020-01-02 09:00:00", "SH")
    _log(MODE + " 已注册定时器，观察模式不会查询账户、报单或撤单")


def handlebar(ContextInfo):
    # The timer is the only writer. Never submit on a historical bar.
    pass


def check():
    require(MODE == "OBSERVE" and not ACCOUNT and not LIVE_CAPITAL, "自检只用于未配置账户的观察副本")
    require(len(STOCKS) == 105 and STOCKS == sorted(set(STOCKS)), "股票池错误")
    require(stamp("20260203", 39) == "20260203100900", "分钟换算错误")
    require(quote_from(dict(volume=8, amount=8000, low=10, high=10, close=10), 10)["volume"] == 800,
            "量单位换算错误")
    dates = ["202601%02d" % i for i in range(1, 21)]
    prior = {c: [(10., 10., 1e8)] * 20 for c in CODES}
    quotes = {c: dict(close=10., ref=10., volume=100000) for c in CODES}
    quotes[ETF]["close"] = 9.5
    state = new_day(None, "20260121", dates, prior, quotes, {})
    require(state["targets"] == STOCKS[:5] and state["exposure"] == .5, "急跌信号异常")
    require(len(propose(state, 41, quotes, OBSERVE_CAPITAL, {})) == 5, "预算异常")
    _log("自检通过，原105股 + 510300，默认只观察，未调用行情或交易接口")


if __name__ == "__main__" and "--check" in getattr(sys, "argv", []):
    check()
