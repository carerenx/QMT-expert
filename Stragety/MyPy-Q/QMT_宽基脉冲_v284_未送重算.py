# -*- coding: utf-8 -*-
# 离线自检 python Stragety/MyPy-Q/QMT_宽基脉冲_v284_未送重算.py --check
# 国金 QMT 内置 Python，主图 510300.SH 1分钟，运行模型。默认 OBSERVE 只观察。
# 实盘仅限独立账户。另存副本配置 ACCOUNT、LIVE_CAPITAL 和 MODE="LIVE" 后在交易端运行。
# 10:02至10:05前完成计算。报价、逐笔写盘后再查时钟，跨分钟未发部分不沿用旧报价。
# 首批买入已调用部分时，回报核齐后仅在原20分钟内按原预算与新行情重算确定未调用的股票。
# 观察 09:35出09:33候选，10:09查退出盘口，10:10和10:11复读10:09报价，换仓日10:29再查买价。
# 未触发日只读演练十点合格的两列前五，按各自预算独立核对，不产生信号或委托。
# 观察页固定首读限价和股数核对两次五档。申报前按本笔股数记录同批五档，不参与决策。
# 10:00 原105股，20日成交额中位≥1亿，3<价<90，有量且绝对涨跌<9.3%。
# 510300 十日跌超4%优先取高波动五股持12日，半仓，前三日修复后第4日加仓。
# 否则三日涨超2.5%取滞后动量五股持3日。到期先卖后买，前两根量的1%，限价±1%。
# 部署、具体时间和验证见 QMT_宽基脉冲_v284_未送重算.md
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
NAME = "Impulse284"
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
ORIGINAL_NAMES = dict(zip(STOCKS, """
平安银行 中兴通讯 中联重科 美的集团 云南白药 泸州老窖 长安汽车 铜陵有色 格力电器 长春高新 京东方A 中航飞机 五粮液 双汇发展 紫光股份
锡业股份 华东医药 新和成 华兰生物 大族激光 美年健康 紫光国微 三花智控 国轩高科 中环股份 中航光电 科大讯飞 大华股份 歌尔股份 北方华创
海康威视 科伦药业 欧菲光 赣锋锂业 天齐锂业 立讯精密 比亚迪 龙蟒佰利 天赐材料 牧原股份 恩捷股份 深南电路 浦发银行 民生银行 宝钢股份
华能水电 中国石化 中信证券 三一重工 招商银行 中国联通 同仁堂 上汽集团 北方稀土 中国船舶 生益科技 复星医药 恒瑞医药 万华化学 江西铜业
盛和资源 国电南瑞 片仔癀 通威股份 亨通光电 中金黄金 贵州茅台 中天科技 中国软件 山东黄金 恒生电子 长电科技 海螺水泥 用友网络 青岛啤酒
福耀玻璃 海尔智家 三安光电 中航沈飞 山西汾酒 伊利股份 长江电力 隆基股份 中国神华 恒立液压 工业富联 兴业银行 农业银行 中国平安 工商银行
中国铝业 中国太保 长城汽车 中国建筑 华泰证券 中国中车 中国石油 紫金矿业 中科曙光 药明康德 海天味业 韦尔股份 华友钴业 兆易创新 洛阳钼业
""".split()))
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


def same_window(day, minute, now):
    return now.strftime("%Y%m%d%H%M") == stamp(day, minute - 1)[:12]


def skip_window(state, minute, at, step, remaining, entered):
    # No order already handed to the API may be removed here.
    require(all(item["key"] not in state["orders"] for item in remaining), "未送标识已在账本")
    state["last"] = max(state["last"], minute)
    missed = [item["code"] for item in remaining]
    miss = dict(minute=minute, at=at.isoformat(), step=step, unsent=missed, entered=list(entered))
    if minute == start_buy(state):
        if not entered:
            state["budget"] = None
        elif remaining and not state["halt"] and all(item["side"] == 1 for item in remaining):
            prior = [state["orders"][key] for key in entered]
            require(all(o["side"] == 1 and o["start"] == minute and o.get("call_check") for o in prior),
                    "已调用记录不完整")
            require(not set(missed).intersection(o["code"] for o in prior) and len(set(missed)) == len(missed),
                    "本批股票重复")
            require(state["budget"] is not None and all(
                item["start"] == minute and item["code"] in state["budget"]
                and item["code"] not in state["exhausted"] for item in remaining), "未调用预算不明")
            # Only keep eligibility. The original request is never dispatched later.
            miss["eligible"] = {item["code"]: dict(key=item["key"], budget=state["budget"][item["code"]])
                                for item in remaining}
        else:
            for code in missed:
                if code not in state["exhausted"]:
                    state["exhausted"].append(code)
    state.setdefault("window_misses", []).append(miss)
    save(state)
    _log("时窗结束 {} 阶段{} 本批已调用{}笔 未调用{}".format(minute, step, len(entered), missed))


def dispatch(C, state, requests):
    live_enabled()
    entered = []
    for index, o in enumerate(requests):
        require(C.is_last_bar() and not C.do_back_test and not state["halt"], "禁止历史委托")
        key = o["key"]
        minute = o["start"]
        require(key not in state["orders"] and o["code"] in STOCKS and minute == state["last"], "重复或未知委托")
        now = observed_at()
        if not same_window(state["day"], minute, now):
            skip_window(state, minute, now, "before_save", requests[index:], entered)
            return
        args = (23 if o["side"] > 0 else 24, 1101, ACCOUNT, symbol(o["code"]),
                11, o["limit"], o["qty"], NAME, 1, key, C)
        # Reference a missed initial request only on the first subsequent attempt for this code.
        if o["side"] == 1 and state.get("window_misses"):
            entry = next((m["eligible"][o["code"]] for m in state["window_misses"]
                          if o["code"] in m.get("eligible", {})), None)
            if entry and not any(row["side"] == 1 and row["code"] == o["code"]
                                 for row in state["orders"].values()):
                require(start_buy(state) < minute < start_buy(state) + 20
                        and entry["budget"] == state["budget"][o["code"]]
                        and not any(row["start"] < minute for row in outstanding(state).values()),
                        "未调用买入的时窗、预算或回报不符")
                o["replaces_unsent"] = entry["key"]
        state["orders"][key] = o
        save(state)
        # No logging or disk I/O between the last clock read and the API call.
        at = observed_at()
        if at < now or not same_window(state["day"], minute, at):
            del state["orders"][key]
            skip_window(state, minute, at, "after_save", requests[index:], entered)
            return
        passorder(*args)
        entered.append(key)
        o["call_check"] = at.isoformat()
        _log("已调用委托接口 {} {} 股 限价 {}".format(key, o["qty"], o["limit"]))
    if entered:
        save(state)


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
    return dict(close=close, volume=volume, amount=amount, ref=number(ref, True), outside=outside)


def snapshot(C, codes, day, minute, observed_ticks=None):
    label = stamp(day, minute)
    raw = bars(C, codes, "1m", label, label, True)
    ticks = C.get_full_tick([symbol(c) for c in codes])
    if observed_ticks is not None:
        observed_ticks.update(ticks)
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


def watch_plan(day, dates, history, ref, old):
    """No intraday stock prices or volumes. ETF reference is known only on the trading day."""
    require(len(dates) == 20 and sorted(set(dates)) == dates and "20200101" <= dates[0]
            and dates[-1] < day and set(history) == set(CODES), "盘前历史日期或名单不符")
    if old:
        require(old["day"] == dates[-1] or (old["day"] < dates[-1] and not old["left"]),
                "持有期有缺日，请先核对")
    ratios = {}
    liquid = []
    amounts = {}
    for code in CODES:
        data = history[code]
        require(len(data) == 20, "历史不足 " + code)
        ratios[code] = [number(x[0], True) / number(x[1], True) for x in data]
        require(all(abs(r - 1) < .12 for r in ratios[code]), "复核历史参考价 " + code)
        amounts[code] = statistics.median(number(x[2]) for x in data)
        if code != ETF and amounts[code] >= 1e8:
            liquid.append(code)
    base = number(ref, True)
    dip = {c: statistics.stdev(math.log(x) for x in ratios[c]) for c in liquid}
    jump = {c: product(ratios[c][:10]) - 1 for c in liquid}
    carry = old["targets"] if old and old["left"] else []
    return dict(day=day, dates=dates, reference=base, carry=carry, amounts=amounts,
                below=base * .96 / product(ratios[ETF][-9:]), above=base * 1.025 / product(ratios[ETF][-2:]),
                dip=sorted(liquid, key=lambda c: (-dip[c], c)), dip_score=dip,
                jump=sorted(liquid, key=lambda c: (-jump[c], c)), jump_score=jump,
                excluded=sorted(set(STOCKS) - set(liquid)))


def early_order(plan, quotes):
    """Keep both scores unchanged. At ten o'clock the full daily screen still runs."""
    require(set(quotes) == set(STOCKS), "09:33股票范围不全")
    qualified = set()
    for code in STOCKS:
        row = quotes[code]
        px = number(row["close"], True)
        change = px / number(row["ref"], True) - 1
        require(abs(change) < .12, "复核参考价 " + code)
        if number(row["volume"]) > 0 and 3 < px < 90 and abs(change) < .093:
            qualified.add(code)
    return {side: sorted(plan[side], key=lambda c: c not in qualified)[:10] for side in ("dip", "jump")}


def early_read(C, plan):
    require(MODE == "OBSERVE", "仅观察模式可读早盘提示")
    if plan["carry"]:
        return dict(status="carry")
    started = observed_at()
    day = plan["day"]
    expected = day + "0935"
    if started.strftime("%Y%m%d%H%M") != expected:
        return dict(status="missed", start=started.isoformat())
    data = dict(label=stamp(day, 3), start=started.isoformat())
    try:
        quotes = snapshot(C, STOCKS, day, 3)
        end = observed_at()
        data.update(end=end.isoformat(), quotes=quotes)
        if end < started or end.strftime("%Y%m%d%H%M") != expected:
            data["status"] = "late"
        else:
            data["groups"] = early_order(plan, quotes)
            data["status"] = "ok"
    except Exception as exc:
        data.update(status="failed", error=str(exc), end=observed_at().isoformat())
        _log("09:33候选不可用，保留原序 " + str(exc))
    return data


def early_panel(plan, side):
    data = plan.get("early", {})
    if data.get("status") == "carry":
        return ""
    if data.get("status") != "ok":
        labels = dict(failed="取数或核对失败", late="读取跨分钟", missed="错过09:35")
        return "<p>没有09:33候选 · {}，下列为原序。</p>".format(labels.get(data.get("status"), "未记录"))
    names = data["groups"][side]
    parts = ['<div class="early"><b>09:33 量价优先 · 先看五只</b><ol>']
    for c in names[:5]:
        parts.append("<li>{} {}　<small>原第 {} 名</small></li>".format(
            c, ORIGINAL_NAMES[c], plan[side].index(c)+1))
    parts.append("</ol><small>随后五只　{}</small></div>".format("　".join(names[5:]) or "无"))
    parts.append("<b>历史评分原序</b><br><small>十点仍核对全部股票，条件可能变化。</small>")
    return "".join(parts)


def early_changes(plan, state):
    data = plan.get("early", {})
    if data.get("status") != "ok":
        return ""
    names = data["groups"][state["mode"]]
    first = names[:5]
    actual = state["targets"]
    dropped = [c for c in first if c not in actual]
    entered = [c for c in actual if c not in first]
    changed = [c for c in STOCKS if data["quotes"][c]["ref"] != state["snapshot"][c]["ref"]]
    parts = ["<h2>09:33 候选与十点结果</h2>"]
    if changed or plan["reference"] != state["snapshot"][ETF]["ref"]:
        parts.append("<strong>两次参考价有变化，请复核。股票 {} 只。</strong>".format(len(changed)))
    parts.append("<p>前五命中 {} / 5　·　前十覆盖 {} / 5　·　{}</p>".format(
        len(set(first) & set(actual)), len(set(names) & set(actual)),
        "顺序一致" if first == actual else "名单或顺序有变化"))
    if dropped or entered:
        parts.append("<p>退出前五　{}<br>十点递补　{}</p>".format(
            "　".join(dropped) or "无", "　".join(entered) or "无"))
    return "".join(parts)


def watch_page(plan, history_only=False):
    """Local, self-contained read-only page. Never interpreted as orders."""
    label = "历史回放" if history_only else "早盘观察"
    carry = plan["carry"]
    status = "持有期延续，今天不重新选股 · " + "  ".join(carry) if carry else "等待 10:00 量价确认"
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>原105股 · ' + plan["day"] + ' · ' + label + '</title>',
             """<style>
body{background:#f3f5f6;color:#172d38;font:16px/1.55 'Microsoft YaHei',sans-serif;
margin:0 auto;padding:24px;max-width:1060px;font-variant-numeric:tabular-nums}
section{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}
h1{font-size:27px;margin:4px 0}h2{margin:0 0 6px;font-size:21px;color:#116759}
article{background:white;border-top:4px solid #117e6c;padding:18px}
.early{padding:12px 14px;margin:10px 0 16px;background:#f0f6f6;border-radius:6px}
.early ol{margin:6px 0 10px;padding-left:24px}.early li{padding:2px 0}
article+article{border-color:#335da3}article+article h2{color:#335da3}
small,footer{color:#435767}p{margin:8px 0 16px}table{width:100%;border-collapse:collapse;font-size:14px}
td,th{border-bottom:1px solid #e6edef;padding:7px 2px;text-align:right}
th{color:#526671;font-weight:400}td:nth-child(2),th:nth-child(2){text-align:left;padding-left:12px}
tr:nth-child(-n+5) td{background:#f5f8fa}summary{padding-top:12px;cursor:pointer}
footer{margin-top:16px;font-size:14px}@media(max-width:800px){section{grid-template-columns:1fr}
body{padding:12px}article{padding:10px}h1{font-size:22px}}
</style><body>""",
             '<small>原105股　/　{}　/　{}　/　仅供核对</small>'.format(label, plan["day"]),
             '<h1>' + status + '</h1>',
             '<p>510300 参考价 {:.3f} 元　·　历史截至 {}　·　成交额合格 {} / 105</p><section>'.format(
                 plan["reference"], plan["dates"][-1], len(plan["dip"]))]
    for side in ("dip", "jump"):
        if side == "dip":
            title = "急跌优先 · 低于 {:.6f} 元".format(plan["below"])
            score = "波动"
        else:
            title = "急涨 · 高于 {:.6f} 元".format(plan["above"])
            score = "滞后涨幅"
        parts.append("<article><h2>" + title + "</h2>")
        parts.append(early_panel(plan, side))
        for start, end in [(0, 10), (10, len(plan[side]))]:
            if start and end <= start:
                break
            if start:
                parts.append("<details><summary>其余 {} 只递补顺序</summary>".format(end - start))
            parts.append("<table><thead><tr><th>序</th><th>代码 · 原名</th><th>" + score +
                         "</th><th>额 / 亿</th></tr></thead><tbody>")
            for i, c in enumerate(plan[side][start:end], start + 1):
                parts.append("<tr><td>{}</td><td>{} {}</td><td>{:.2%}</td><td>{:.2f}</td></tr>".format(
                    i, c, ORIGINAL_NAMES[c], plan[side + "_score"][c], plan["amounts"][c] / 1e8))
            parts.append("</tbody></table>")
            if start:
                parts.append("</details>")
        parts.append("</article>")
    parts.append("</section><footer>边界为近似显示值，按未舍入收益判定。股票名称沿用原名单，以代码为准。"
                 "额为前20日成交额中位数。两列均为条件顺序，实际按十点有量、价格在3元至90元之间且"
                 "绝对涨跌低于9.3%逐只筛选，取前五只。<br>未过成交额门槛 · " +
                 (" ".join(plan["excluded"]) or "无") + "</footer></body></html>")
    return "\n".join(parts)


def result_page(state, plan=None, history_only=False):
    """Write confirmation separately, keeping the earlier watchlist unchanged."""
    mode = state["mode"]
    fresh = (mode == "dip" and state["left"] == 11) or (mode == "jump" and state["left"] == 2)
    label = "历史回放" if history_only else "只读观察"
    ranked = plan[mode] if fresh and plan else []
    preview = state["preview"]
    orders = {o["code"]: o for o in preview["orders"]} if preview else {}
    status = {"cash": "未触发 · 今日无持仓目标", "dip": "急跌", "jump": "急涨"}[mode]
    if mode != "cash":
        status += " · " + ("新一轮" if fresh else "持有期延续")
        status += " · 预算 {:.0%} · 今日后剩 {} 日".format(state["exposure"], state["left"])
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1"><title>十点核查</title>',
             """<style>
body{max-width:940px;padding:22px;margin:auto;font:16px/1.65 'Microsoft YaHei',sans-serif;
color:#172d38;background:#f3f5f6;font-variant-numeric:tabular-nums}
h1{font-size:25px;margin:8px 0}h2{font-size:18px;color:#116759}
div{background:white;border-top:4px solid #117e6c;padding:12px;overflow:auto}
table{border-collapse:collapse;width:100%;white-space:nowrap;font-size:15px}
td,th{padding:10px 8px;text-align:right;border-bottom:1px solid #e6edef}
td:first-child,th:first-child{text-align:left}th,small{color:#435767;font-weight:400}
strong{color:#a04515}li{margin:6px 0}summary{cursor:pointer}</style><body>""",
             "<small>原105股　/　{}　/　{}　/　10:00</small>".format(label, state["day"]),
             "<h1>{}</h1>".format(status),
             "<p>510300　{:.3f} 元　·　十日 {:+.2%}　·　三日 {:+.2%}　·　合格 {} / 105</p>".format(
                 state["snapshot"][ETF]["close"], state["long_move"], state["short_move"], state["eligible"])]
    if state["targets"]:
        parts.append("<div><table><tr><th>代码 · 原名</th><th>原序名次</th><th>十点价</th>"
                     "<th>涨跌</th><th>试算限价</th><th>试算股数</th></tr>")
        depths = []
        for c in state["targets"]:
            row = state["snapshot"][c]
            rank = ranked.index(c) + 1 if c in ranked else None
            if rank:
                depths.append(rank)
            cell = str(rank) if rank else "—"
            if rank and rank > 10:
                cell = "<strong>递补 " + cell + "</strong>"
            price = "{:.2f}".format(orders[c]["limit"]) if c in orders else "—"
            qty = str(orders[c]["qty"]) if c in orders else ("0" if preview else "—")
            parts.append("<tr><td>{} {}</td><td>{}</td><td>{:.2f}</td><td>{:+.2%}</td>"
                         "<td>{}</td><td>{}</td></tr>".format(
                             c, ORIGINAL_NAMES[c], cell, row["close"], row["close"]/row["ref"]-1, price, qty))
        parts.append("</table></div>")
        if fresh and plan:
            parts.append(early_changes(plan, state))
            parts.append("<h2>按原序核对十点递补</h2>")
            if len(depths) != 5 or plan["reference"] != state["snapshot"][ETF]["ref"]:
                parts.append("<strong>参考价或名单有变化，请核对早盘记录。</strong>")
            depth = max(depths) if depths else 0
            parts.append("<p>核对到第 {} 名，前十之外 {} 只。</p>".format(depth, sum(i > 10 for i in depths)))
            if depth > 5:
                parts.append("<details><summary>查看跳过的股票及十点条件</summary><ol>")
                for c in ranked[:depth]:
                    if c in state["targets"]:
                        continue
                    q = state["snapshot"][c]
                    reasons = []
                    if not 3 < q["close"] < 90:
                        reasons.append("价格不在范围内")
                    if q["volume"] <= 0:
                        reasons.append("无量")
                    if abs(q["close"]/q["ref"]-1) >= .093:
                        reasons.append("绝对涨跌达到9.3%")
                    parts.append('<li value="{}">{} {}　{}</li>'.format(
                        ranked.index(c)+1, c, ORIGINAL_NAMES[c], "、".join(reasons) or "需核对历史数据修订"))
                parts.append("</ol></details>")
        if preview:
            parts.append("<p>按空仓 {:,.0f} 元和 10:09 报价试算首批，未报单、未计成交。</p>".format(state["capital"]))
        elif fresh:
            parts.append("<p>尚无首批试算。仅在 10:10 采集，错过不补。</p>")
    parts.append(read_summary(state))
    parts.append(drill_panel(state))
    parts.append(book_summary(state))
    parts.append(rotation_panel(state))
    parts.append("<small>名称沿用历史名单，以代码为准。仅作核对。</small></body></html>")
    return "\n".join(parts)


def publish_result(state):
    prefix = path_for(state["day"])[:-5]
    plan = None
    if os.path.exists(prefix + "_watch.json"):
        with open(prefix + "_watch.json", "r", encoding="utf-8") as f:
            plan = json.load(f)
        require(plan["day"] == state["day"], "早盘表日期错误")
    with open(prefix + "_result.html.tmp", "w", encoding="utf-8") as f:
        f.write(result_page(state, plan))
    os.replace(prefix + "_result.html.tmp", prefix + "_result.html")
    _log("十点核查页 " + prefix + "_result.html")


def publish_watch(C, day, now):
    old = load_last(day)
    if old and old["day"] == day:
        return
    path = path_for(day)[:-5] + "_watch"
    if os.path.exists(path + ".json"):
        with open(path + ".json", "r", encoding="utf-8") as f:
            plan = json.load(f)
        require(plan["day"] == day, "观察日期不符")
    else:
        prior = history_at(C, day)
        ref = C.get_full_tick([symbol(ETF)])[symbol(ETF)]["lastClose"]
        plan = watch_plan(day, prior[0], prior[1], ref, old)
        plan["captured"] = now.isoformat()
        plan["early"] = early_read(C, plan)
        with open(path + ".json.tmp", "w", encoding="utf-8") as f:
            json.dump(plan, f, allow_nan=False, ensure_ascii=False, indent=2)
        os.replace(path + ".json.tmp", path + ".json")
    with open(path + ".html.tmp", "w", encoding="utf-8") as f:
        f.write(watch_page(plan))
    os.replace(path + ".html.tmp", path + ".html")
    _log("早盘条件表 " + path + ".html")
    if plan["carry"]:
        _log("持有期延续 " + " ".join(plan["carry"]))
    else:
        _log("510300 急跌低于 {:.6f}  急涨高于 {:.6f}".format(plan["below"], plan["above"]))
        for side in ("dip", "jump"):
            _log(side + " 条件前十 " + " ".join(plan[side][:10]))
            if plan.get("early", {}).get("status") == "ok":
                _log(side + " 09:33候选 " + " ".join(plan["early"]["groups"][side][:5]))


def open_day(C, old, day):
    began = observed_at()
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
    if MODE == "OBSERVE" and old:
        state["exit_watch"] = [c for c in old["targets"] if c not in state["targets"]]
    decided = observed_at()
    require(began <= decided and day + "1002" <= began.strftime("%Y%m%d%H%M")
            and decided.strftime("%Y%m%d%H%M") < day + "1005", "十点决策越过时窗，未开新计划")
    state.update(run=MODE, idle=idle, locks=locks, capital=LIVE_CAPITAL if MODE == "LIVE" else OBSERVE_CAPITAL,
                 snapshot=quotes, dates=dates, prior=history, captured=decided.isoformat(), decision_start=began.isoformat())
    save(state)
    _log("{} 10:00 十日{:.3%} 三日{:.3%} 合格{} {} 剩{}日 目标{} 仓位上限参考{:.0%}".format(
        day, state["long_move"], state["short_move"], state["eligible"], state["mode"],
        state["left"], " ".join(state["targets"]) or "空仓", state["exposure"] if state["targets"] else 0.))
    return state


def observed_at():
    return datetime.datetime.now()


def check_names(state, groups=None):
    if state["targets"]:
        return list(state["targets"])
    quotes = state["snapshot"]
    plan = watch_plan(state["day"], state["dates"], state["prior"], quotes[ETF]["ref"], None)
    names = set(plan["dip"][:10]) | set(plan["jump"][:10])
    if MODE == "OBSERVE" and state["mode"] == "cash":
        # Use the full ten o'clock screen. Keep the original panel even if an alternate ranks below ten.
        eligible = {c for c in STOCKS if 3 < quotes[c]["close"] < 90 and quotes[c]["volume"] > 0
                    and abs(quotes[c]["close"]/quotes[c]["ref"] - 1) < .093}
        for side in ("dip", "jump"):
            selected = [c for c in plan[side] if c in eligible][:5]
            names.update(selected)
            if groups is not None:
                groups[side] = selected
    return [ETF] + sorted(names)


def cash_drill(state, mode, names, quotes):
    require(MODE == "OBSERVE" and state["mode"] == "cash" and not state["targets"], "仅未触发日演练")
    require(mode in ("dip", "jump"), "演练方向无效")
    result = dict(names=list(names), status="short")
    if len(names) != 5 or len(set(names)) != 5:
        return result
    missing = [c for c in [ETF] + names if c not in quotes]
    if missing:
        return dict(result, status="missing", codes=missing)
    changed = [c for c in [ETF] + names if quotes[c]["ref"] != state["snapshot"][c]["ref"]]
    if changed:
        return dict(result, status="reference", codes=changed)
    # Never give the proposal function a live state, a shallow copy or any live order identifiers.
    sandbox = dict(day=state["day"], mode=mode, targets=list(names), opening={}, positions={}, orders={},
                   exposure=.5 if mode == "dip" else 1., last=39, budget=None, exhausted=[], refill=False,
                   refs={c: quotes[c]["ref"] for c in names}, halt="")
    try:
        trial = propose(sandbox, 41, quotes, state["capital"], {})
        sizes = {o["code"]: o["qty"] for o in trial}
        rows = {}
        for code in names:
            point = quotes[code]
            limit = book_cents(limit_price(point, 1))
            capacity = int(point["volume"]*.01)//100*100
            budget = sandbox["budget"][code]
            reasons = []
            if not sizes.get(code, 0):
                if capacity == 0:
                    reasons.append("容量")
                # A one-lot gross in yuan equals the price of a share in cents.
                if reserve(limit) > budget:
                    reasons.append("预算")
            rows[code] = dict(qty=sizes.get(code, 0), limit=limit, capacity=capacity,
                              budget=budget, shortfall="、".join(reasons))
        return dict(result, status="ok", rows=rows)
    except Exception as exc:
        flagged = [c for c in names if quotes[c].get("outside")]
        return dict(result, status="outside" if flagged else "failed", codes=flagged, error=str(exc))


def drill_label(first, current, code, terms):
    if not terms["qty"]:
        return "零股"
    if not current:
        return "未取得"
    if current.get("status") != "ok":
        return "未核实"
    if current["quotes"][ETF]["ref"] != first["quotes"][ETF]["ref"]:
        return "基金前收变化"
    base = first.get("book", {}).get(code, {})
    row = current.get("book", {}).get(code, {})
    if base.get("limit") != terms["limit"]:
        return "未核实"
    check = depth_check(row, base, terms["qty"])
    if check is None:
        return "未核实"
    lots = depth_label(check, "lots")
    shares = depth_label(check, "shares")
    if lots == shares:
        return lots
    return lots + " / <strong>" + shares + "</strong>"


def drill_panel(state):
    reads = state.get("reads", {})
    first = reads.get("1010", {})
    if state["mode"] != "cash" or first.get("status") != "ok" or not first.get("drills"):
        return ""
    parts = ["<h2>未触发日演练 · 无交易信号</h2>",
             "<p>两列各按空仓 {:,.0f} 元独立试算，不合并、不下单。以十点全池资格选前五。"
             "两次五档都用首读量价，分别假设原始量为手 / 股。相同只写一次，显示量不保证成交。</p>".format(
                 state["capital"])]
    failures = dict(short="合格股不足五只", missing="缺首读报价", reference="首读前收变化",
                    outside="首读量额超界", failed="试算未完成")
    for mode, title in (("dip", "假设急跌 · 半仓"), ("jump", "假设急涨 · 全仓")):
        case = first["drills"][mode]
        if case["status"] != "ok":
            parts.append("<p>{}　{}　{}</p>".format(title, failures[case["status"]], " ".join(case.get("codes", []))))
            continue
        rows = case["rows"]
        positive = sum(r["qty"] > 0 for r in rows.values())
        parts.append("<details open><summary>{}　试算量非零 {} / 5</summary><div><table>"
                     "<tr><th>代码</th><th>预算（元）</th><th>限价</th><th>容量（股）</th><th>试算（股）</th>"
                     "<th>10:10 手 / 股</th><th>10:11 手 / 股</th></tr>".format(title, positive))
        for code in case["names"]:
            terms = rows[code]
            size = "{:,}".format(terms["qty"])
            if terms.get("shortfall"):
                size = "<strong>0 · " + terms["shortfall"] + "不足</strong>"
            parts.append("<tr><td>{}</td><td>{:,.2f}</td><td>{:.2f}</td><td>{:,}</td><td>{}</td>"
                         "<td>{}</td><td>{}</td></tr>".format(
                             code, terms["budget"], terms["limit"]/100, terms["capacity"], size,
                             drill_label(first, first, code, terms), drill_label(first, reads.get("1011"), code, terms)))
        parts.append("</table></div></details>")
    return "".join(parts)


def compare_reads(first, second):
    require(set(first) == set(second) and first, "两次复读名单不一致")
    changes = {}
    for code in sorted(first):
        a = first[code]
        b = second[code]
        fields = [key for key in ("ref", "close", "volume", "amount") if a[key] != b[key]]
        if code != ETF:
            if int(a["volume"] * .01) // 100 != int(b["volume"] * .01) // 100:
                fields.append("capacity")
            if limit_price(a, 1) != limit_price(b, 1):
                fields.append("buy")
            if limit_price(a, -1) != limit_price(b, -1):
                fields.append("sell")
        if fields:
            changes[code] = fields
    return changes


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


def depth_panel(item, original=None, preview=None):
    source = original if original is not None else item
    base = source.get("book", {}) if source.get("status") == "ok" else {}
    quantities = {o["code"]: o["qty"] for o in preview["orders"]} if preview is not None else {}
    label = "空仓试算" if preview is not None else "分钟量 1% 整手容量"
    if original is not None:
        label = "固定首读限价和股数 · " + label
    rows = []
    missing = 0
    different = 0
    for code, row in sorted(item["book"].items()):
        first = base.get(code, {})
        qty = quantities.get(code, 0) if preview is not None else int(first.get("minute_volume", 0)*.01)//100*100
        result = depth_check(row, first, qty)
        if result is None:
            missing += 1
            rows.append("<tr><td>{}</td><td colspan='7'>五档或对照条件未核实</td></tr>".format(code))
            continue
        lot = depth_label(result, "lots")
        share = depth_label(result, "shares")
        if lot != share:
            different += 1
            share = "<strong>" + share + "</strong>"
        rows.append("<tr><td>{}</td><td>{:.2f}</td><td>{}</td><td>{:+d}</td>"
                    "<td>{:,}</td><td>{:,}</td><td>{}</td><td>{}</td></tr>".format(
                        code, result["limit"]/100, qty, result["margin"], result["top"], result["total"], lot, share))
    return ("<details{}><summary>五档 · {}　按手与按股结果不同 {} · 未核实 {}</summary>"
            "<div><small>首档与合计均为原始量，合计仅含限价内的对手盘。数量单位待核实，显示量不保证成交。</small>"
            "<table><tr><th>代码</th><th>限价</th><th>股数</th><th>余量（分）</th>"
            "<th>首档</th><th>五档合计</th><th>若为手</th><th>若为股</th></tr>{}</table></div></details>").format(
                " open" if preview is not None else "", label, different, missing, "".join(rows))


def book_rows(ticks, quotes, end, side):
    result = {}
    for code in quotes:
        if code == ETF:
            continue
        try:
            tick = ticks[symbol(code)]
            result[code] = book_row(tick, quotes[code], end, side)
        except Exception as exc:
            result[code] = dict(status="unknown", error=str(exc))
            continue
        if result[code]["status"] == "ok":
            try:
                result[code]["depth"] = depth_levels(tick, side)
            except Exception as exc:
                result[code]["depth_error"] = str(exc)
    return result


def observe_exits(C, state):
    require(MODE == "OBSERVE", "仅观察退出名单")
    codes = state.get("exit_watch")
    if not codes or "exit_read" in state:
        return
    day = state["day"]
    started = observed_at()
    if started.strftime("%Y%m%d%H%M") != day + "1009":
        return
    item = dict(start=started.isoformat(), label=stamp(day, 38), codes=codes)
    state["exit_read"] = item
    try:
        ticks = {}
        quotes = snapshot(C, codes, day, 38, ticks)
        end = observed_at()
        item.update(end=end.isoformat(), quotes=quotes)
        if end < started or end.strftime("%Y%m%d%H%M") != day + "1009":
            item["status"] = "late"
        else:
            item.update(status="ok", book=book_rows(ticks, quotes, end, -1))
    except Exception as exc:
        item["status"] = "failed"
        item["error"] = str(exc)
        item.setdefault("end", observed_at().isoformat())
    save(state)


def needs_rotation(state):
    return bool(state.get("exit_watch") and state["targets"])


def rotation_terms(quote):
    return dict(limit=book_cents(limit_price(quote, 1)), lots=int(quote["volume"] * .01) // 100,
                outside=bool(quote.get("outside")))


def observe_rotation(C, state):
    require(MODE == "OBSERVE", "仅观察换仓")
    if not needs_rotation(state) or "rotation_read" in state:
        return
    day = state["day"]
    expected = day + "1029"
    started = observed_at()
    if started.strftime("%Y%m%d%H%M") != expected:
        return
    codes = list(state["targets"])
    item = dict(start=started.isoformat(), label=stamp(day, 58), codes=codes)
    state["rotation_read"] = item
    try:
        ticks = {}
        quotes = snapshot(C, codes, day, 58, ticks)
        end = observed_at()
        item.update(end=end.isoformat(), quotes=quotes)
        if end < started or end.strftime("%Y%m%d%H%M") != expected:
            item["status"] = "late"
        else:
            prior = state.get("reads", {}).get("1010", {})
            first = prior.get("quotes", {}) if prior.get("status") == "ok" else {}
            terms = {}
            for code in codes:
                value = quotes[code]
                check = rotation_terms(value)
                check["changed_ref"] = value["ref"] != state["refs"][code]
                if code in first and not check["changed_ref"] and value["ref"] == first[code]["ref"]:
                    check["before"] = rotation_terms(first[code])
                terms[code] = check
            item.update(status="ok", book=book_rows(ticks, quotes, end, 1), terms=terms)
    except Exception as exc:
        item["status"] = "failed"
        item["error"] = str(exc)
        if "end" not in item:
            item["end"] = observed_at().isoformat()
    save(state)


def rotation_panel(state):
    if not needs_rotation(state):
        return ""
    text = ("<h2>10:29 换仓观察</h2><p>今日有旧目标退出。10:10 的空仓试算不含换仓资金。"
            "下表含可能续持的股票，不代表已卖出旧股或可以买入。</p>")
    item = state.get("rotation_read")
    if not item:
        return text + "<p>尚无 10:29 读数，错过不补。</p>"
    if item["status"] != "ok":
        return text + "<p>10:28 分钟线未按时取得或核对失败。</p>"
    rows = []
    for code in item["codes"]:
        row = item["terms"][code]
        first = row.get("before")
        note = []
        if row["changed_ref"]:
            note.append("参考价变化")
        if row["outside"]:
            note.append("量额超界")
        if not first:
            note.append("无可比首读")
        elif first["outside"]:
            note.append("首读量额超界")
        rows.append("<tr><td>{}</td><td>{}</td><td>{:.2f}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            code, "{:.2f}".format(first["limit"]/100) if first else "—", row["limit"]/100,
            first["lots"] if first else "—", row["lots"], "、".join(note) or "—"))
    return (text + "<p>按两次报价计算假设限价（元）和分钟量 1% 的整手容量（手）。</p>"
            "<div><table><tr><th>代码</th><th>10:10 限价</th><th>10:29 限价</th>"
            "<th>10:10 容量</th><th>10:29 容量</th><th>复核</th></tr>" +
            "".join(rows) + "</table></div>" + book_panel("10:29 换仓候选 · 买价上界", item))


def book_panel(title, item, original=None, preview=None):
    if not item:
        return ""
    if item["status"] != "ok":
        return "<p>{}　未按时取得完整报价。</p>".format(title)
    if not item.get("book"):
        return ""
    data = item["book"]
    rows = []
    missing = 0
    outside = 0
    for code, r in sorted(data.items()):
        if r["status"] != "ok":
            missing += 1
            issue = "盘口异时 " + r["timetag"][9:] if r["status"] == "time" else "字段缺失或冲突"
            rows.append("<tr><td>{}</td><td colspan='6'>{}</td></tr>".format(code, issue))
            continue
        margin = r["margin"]
        outside += int(margin < 0)
        label = "{:+d}".format(margin)
        if margin <= 0:
            label = "<strong>" + label + (" 越界" if margin < 0 else " 压线") + "</strong>"
        source = {"ask": "卖一", "bid": "买一", "last": "最近", "ref": "前收"}[r["source"]]
        if r["subcent_reference"]:
            source += "（参考价非整分）"
        rows.append("<tr><td>{}</td><td>{}</td><td>{:.2f}</td><td>{} {:.2f}</td>"
                    "<td>{:.2f}</td><td>{}</td><td>{:.2f}</td></tr>".format(
                        code, r["timetag"][9:], r["limit"]/100, source, r["base"]/100,
                        r["edge"]/100, label, r["lag"]))
    return ("<details open><summary>{}　{} 只 · 越界 {} · 未核实 {}</summary>"
            "<div><table><tr><th>代码</th><th>盘口时间</th><th>假设限价</th><th>基准</th>"
            "<th>边界</th><th>余量（分）</th><th>时差（秒）</th></tr>{}</table></div></details>").format(
                title, len(data), outside, missing, "".join(rows)) + depth_panel(item, original, preview)


def book_summary(state):
    parts = []
    if state.get("exit_watch"):
        if "exit_read" in state:
            parts.append(book_panel("10:09 退出观察 · 卖价下界", state["exit_read"]))
        else:
            parts.append("<p>尚无 10:09 退出观察，过时不补。</p>")
    for key, title in (("1010", "10:10 买价上界"), ("1011", "10:11 复读对照 · 买价上界")):
        row = state.get("reads", {}).get(key)
        if row and "book" in row:
            original = (state["reads"].get("1010") or {}) if key == "1011" else None
            parts.append(book_panel(title, row, original, state.get("preview")))
    if not parts:
        return ""
    return ("<h2>盘口与连续竞价范围</h2><p>按分钟价试算，含未申报的观察股。"
            "价格表按各次报价，五档复读沿用首读条件。时差为请求结束与盘口之差，不能据此确认可交易或已成交。</p>" + "".join(parts))


def read_minute(C, state, minute):
    require(MODE == "OBSERVE", "仅观察模式可复读")
    if minute not in (41, 42):
        return
    reads = state.setdefault("reads", {})
    key = "1010" if minute == 41 else "1011"
    if key in reads or (minute == 41 and state["preview"] is not None):
        return
    groups = {}
    codes = check_names(state, groups)
    day = state["day"]
    started = observed_at()
    expected = day + key
    require(started.strftime("%Y%m%d%H%M") == expected, "已过复读分钟")
    item = dict(start=started.isoformat(), label=stamp(day, 39), codes=codes)
    reads[key] = item
    try:
        ticks = {}
        quotes = snapshot(C, codes, day, 39, ticks)
        end = observed_at()
        item.update(end=end.isoformat(), quotes=quotes)
        if end < started or end.strftime("%Y%m%d%H%M") != expected:
            item["status"] = "late"
            _log("10:09 报价跨分钟，未用于试算")
            return
        item["status"] = "ok"
        item["book"] = book_rows(ticks, quotes, end, 1)
        if minute == 41 and groups:
            item["drills"] = {k: cash_drill(state, k, names, quotes) for k, names in groups.items()}
        fresh = (state["mode"] == "dip" and state["left"] == 11) or (
            state["mode"] == "jump" and state["left"] == 2)
        if minute == 41 and fresh:
            orders = propose(state, 41, quotes, state["capital"], {})
            state["preview"] = dict(quotes=quotes, orders=orders, at=end.isoformat())
            _log("观察，按独立空仓试算，未下单 " + str([(o["code"], o["qty"], o["limit"]) for o in orders]))
        if minute == 42 and reads.get("1010", {}).get("status") == "ok":
            changed = compare_reads(reads["1010"]["quotes"], quotes)
            item["changed"] = changed
            if state["preview"] and not any("ref" in fields for fields in changed.values()):
                # Replay the same budget from scratch without altering the earlier decision or balance.
                copy_state = dict(state, last=39, budget=None, exhausted=[], orders={})
                check = propose(copy_state, 41, quotes, state["capital"], {})
                before = {o["code"]: o["qty"] for o in state["preview"]["orders"]}
                after = {o["code"]: o["qty"] for o in check}
                item["qty_changes"] = {c: [before.get(c, 0), after.get(c, 0)] for c in codes
                                       if before.get(c, 0) != after.get(c, 0)}
            _log("10:09 同标签复核，有变化 {} / {}，原试算保留".format(len(changed), len(codes)))
    except Exception as exc:
        item.setdefault("end", observed_at().isoformat())
        item["error"] = str(exc)
        item["status"] = "failed"
        _log("复读或试算未完成 " + str(exc))
    finally:
        save(state)


def read_summary(state):
    reads = state.get("reads", {})
    if not reads:
        return ""
    parts = ["<h2>10:09 分钟线复核</h2>"]
    labels = dict(ok="取得", late="跨分钟", failed="读取或试算失败")
    for key in ("1010", "1011"):
        row = reads.get(key)
        if row:
            parts.append("<p>{} 至 {}　{} 个标的　{}</p>".format(
                row["start"][11:], row["end"][11:], len(row["codes"]), labels[row["status"]]))
        elif key == "1010":
            parts.append("<p>10:10 缺失，不能用第二次读数代替首次试算。</p>")
    second = reads.get("1011", {})
    if "changed" in second:
        changes = second["changed"]
        parts.append("<p>量价、参考价、容量或限价有变化的标的共 {} 个。</p>".format(len(changes)))
        names = dict(close="价格", ref="参考价", volume="成交量", amount="成交额",
                     buy="买限价", sell="卖限价", capacity="整手容量")
        for code, fields in sorted(changes.items()):
            parts.append("<p>{}　{}</p>".format(code, "、".join(names[k] for k in fields)))
        if "qty_changes" in second:
            changed = second["qty_changes"]
            detail = "，".join("{} 从 {} 到 {} 股".format(c, x[0], x[1]) for c, x in sorted(changed.items()))
            parts.append("<p>按第二份报价重算，{}。首次试算保留。</p>".format(detail or "股数不变"))
        elif state["preview"]:
            parts.append("<p>两次输入未通过复算条件，未比较股数。</p>")
    return "".join(parts)


def note_prices(requests, ticks, quotes, day, minute, started, ended):
    # Diagnostics only. Never change the intention or query a second quote.
    expected = stamp(day, minute - 1)[:12]
    timely = (started <= ended and started.strftime("%Y%m%d%H%M") == expected
              and ended.strftime("%Y%m%d%H%M") == expected)
    for order in requests:
        code = order["code"]
        if not timely:
            order["price_check"] = dict(status="late")
            continue
        try:
            row = book_row(ticks[symbol(code)], quotes[code], ended, order["side"])
            require(row["limit"] == book_cents(order["limit"]), "限价不符")
            order["price_check"] = row
        except Exception as exc:
            order["price_check"] = dict(status="unknown", error=str(exc))
            continue
        if row["status"] != "ok":
            continue
        try:
            # Quantities may differ on resubmission. Preserve odd-lot sales as-is.
            depth = depth_levels(ticks[symbol(code)], order["side"])
            snapshot_row = dict(row, depth=depth)
            check = depth_check(snapshot_row, snapshot_row, order["qty"])
            check.update(depth=depth, if_lots=depth_label(check, "lots"), if_shares=depth_label(check, "shares"))
            order["depth_check"] = check
        except Exception as exc:
            order["depth_check"] = dict(status="unknown", error=str(exc))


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
        ticks = {}
        started = observed_at()
        quotes = snapshot(C, codes, state["day"], minute - 2, ticks)
        ended = observed_at()
        if (ended < started or not same_window(state["day"], minute, started)
                or not same_window(state["day"], minute, ended)):
            skip_window(state, minute, ended, "quote", [], [])
            return
        requests = propose(state, minute, quotes, max(0., cash - state["idle"]), free)
        if requests or minute == start_buy(state):
            note_prices(requests, ticks, quotes, state["day"], minute, started, ended)
            state.setdefault("evidence", {})[str(minute)] = dict(
                quotes=quotes, available=cash, sellable=free, at=datetime.datetime.now().isoformat(),
                quote_start=started.isoformat(), quote_end=ended.isoformat(),
                quote_label=stamp(state["day"], minute - 2))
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
        if MODE == "OBSERVE" and _RUNTIME.get("watch") != day and _RUNTIME.get("tried") != (day, minute):
            _RUNTIME["tried"] = (day, minute)
            publish_watch(C, day, now)
            _RUNTIME["watch"] = day
        return
    state = load_last(day)
    if state and state["day"] != day:
        require(not outstanding(state) and not state["halt"], "上次交易未核清，请查柜台")
    if not state or state["day"] != day:
        require(minute <= 35, "错过10:02至10:05采集窗口，未开新计划")
        state = open_day(C, state, day)
    if MODE == "OBSERVE":
        if minute == 40:
            observe_exits(C, state)
        read_minute(C, state, minute)
        if minute == 60:
            observe_rotation(C, state)
        stage = (day, bool(state["preview"]), len(state.get("reads", {})),
                 "exit_read" in state, "rotation_read" in state)
        if _RUNTIME.get("result") != stage:
            publish_result(state)
            _RUNTIME["result"] = stage
        if minute >= (60 if needs_rotation(state) else 42):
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
    one = quote_from(dict(volume=8, amount=8000, low=10, high=10, close=10), 10)
    require(one["volume"] == 800, "量单位换算错误")
    sample = dict(timetag="20240220 10:09:01", askPrice=[17.93], bidPrice=[17.92],
                  askVol=[1], bidVol=[1], lastClose=18., volume=100, lastPrice=17.92)
    detail = book_row(sample, dict(close=17.71, ref=18., volume=100), datetime.datetime(2024, 2, 20, 10, 9, 2), -1)
    require(detail["limit"] == 1754 and detail["margin"] == -2, "盘口复核错误")
    sample.update(bidPrice=[17.92, 17.91, 17.90, 0, 0], bidVol=[1, 2, 3, 0, 0])
    detail.update(depth=depth_levels(sample, -1), limit=1791)
    level = depth_check(detail, detail, 300)
    require(level["total"] == 3 and level["lots"] == 2 and not level["shares"], "五档复核错误")
    sale = dict(code="600570", side=-1, limit=17.91, qty=60)
    moment = datetime.datetime(2024, 2, 20, 10, 9, 2)
    note_prices([sale], {"600570.SH": sample}, {"600570": dict(close=18.09, ref=18., volume=6000)},
                "20240220", 40, moment, moment)
    require(sale["depth_check"]["qty"] == 60 and sale["depth_check"]["lots"] == 1, "零股五档核对错误")
    quotes = {c: dict(ref=10., close=10., volume=100000) for c in STOCKS[:5]+[ETF]}
    empty = dict(day="20240220", mode="cash", targets=[], capital=50000., snapshot=quotes)
    trial = cash_drill(empty, "dip", STOCKS[:5], quotes)
    require(trial["rows"][STOCKS[0]]["qty"] == 400 and not empty["targets"], "未触发日演练错误")
    require(needs_rotation(dict(exit_watch=["600050"], targets=["601633"]))
            and rotation_terms(dict(close=20.99, ref=21., volume=60000))["lots"] == 6, "换仓观察异常")
    require(compare_reads({"000001": one}, {"000001": dict(one, amount=8001)}) == {"000001": ["amount"]},
            "复读检查错误")
    dates = ["202601%02d" % i for i in range(1, 21)]
    prior = {c: [(10., 10., 1e8)] * 20 for c in CODES}
    quotes = {c: dict(close=10., ref=10., volume=100000) for c in CODES}
    quotes[ETF]["close"] = 9.5
    state = new_day(None, "20260121", dates, prior, quotes, {})
    plan = watch_plan("20260121", dates, prior, 10., None)
    plan["early"] = dict(status="ok", quotes=quotes, groups=early_order(plan, {c: quotes[c] for c in STOCKS}))
    require(plan["below"] == 9.6 and "000001" in watch_page(plan), "观察页异常")
    require(plan["early"]["groups"]["dip"] == STOCKS[:10] and "09:33 量价优先" in watch_page(plan),
            "早盘候选异常")
    require(state["targets"] == STOCKS[:5] and state["exposure"] == .5, "急跌信号异常")
    require(len(propose(state, 41, quotes, OBSERVE_CAPITAL, {})) == 5, "预算异常")
    _log("自检通过，原105股 + 510300，默认只观察，未调用行情或交易接口")


if __name__ == "__main__" and "--check" in getattr(sys, "argv", []):
    check()
