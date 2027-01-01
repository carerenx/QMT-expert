# -*- coding: utf-8 -*-
# python -X utf8 Stragety/Impulse/paper_review296.py [V291日期文件目录]。V296.md。仅读，不接账户。
# 从V291完整日账独立复核原105选股、计时、模拟申报、1%分钟容量、两根延迟、十根余单及费用。
# 只支持原始5万元参数。模拟记录不能证明实际成交、时钟、行情或权益来源。
import argparse
import datetime as dt
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

from paper_clock289 import ETF, INITIAL, advance, check, finite, screen, unique, verify_day
from prior_clock290 import starting_states


def same(actual, expected, field):
    if type(expected) is float:
        check(type(actual) in (int, float) and abs(actual-expected) <= 1e-7, field+" 数值不符")
    elif isinstance(expected, dict):
        check(isinstance(actual, dict) and set(actual) == set(expected), field+" 字段或标的不符")
        for name, value in expected.items():
            same(actual[name], value, field+"."+name)
    elif isinstance(expected, list):
        check(isinstance(actual, list) and len(actual) == len(expected), field+" 条数不符")
        for a, b in zip(actual, expected):
            same(a, b, field)
    else:
        check(type(actual) is type(expected) and actual == expected, field+" 不符")


def stamp(raw):
    when = dt.datetime.fromisoformat(raw)
    check(when.tzinfo is None, "时间需为本机记录")
    return when


def origin(s, root):
    day = s["day"]
    source = root["source"]
    info = root["minute"]
    check(root["day"] == info["day"] == day, "启动日期不符")
    status = info["status"]
    check(status in ("ok", "missing", "not_read", "late", "unavailable", "conflict"), "辅助历史状态未知")
    if status != "not_read":
        begin = stamp(info["start"])
        end = stamp(info["end"])
        check(day+"0935" <= begin.strftime("%Y%m%d%H%M") < day+"1000", "预热起点不符")
        if status != "late":
            check(begin <= end and end.strftime("%Y%m%d%H%M") < day+"1000", "预热跨窗")
    bounds = root["bounds"]
    if source == "none":
        check(root["reason"] in ("no_daily", "conflict"), "无辅助历史原因不符")
        return INITIAL
    check(status != "conflict" and root["reason"] == status and source == ("ten" if status == "ok" else "daily"),
          "辅助历史与来源不符")
    dates = s["dates"][-11:]
    bars = s["prior"][ETF]
    check(len(bounds) == 11, "缺少日线范围")
    prices = [(d, b[0], b[1]) for d, b in zip(dates, bounds)]
    daily = starting_states(s["dates"], bars, "daily", prices)
    rows = info.get("rows", [])
    if rows or source == "ten":
        check([r["day"] for r in rows] == dates, "辅助分时日期不一致")
        for j, r in enumerate(rows):
            low = bounds[j][0]
            high = bounds[j][1]
            close = bars[j+9][0]
            check(0 <= r["count"] <= 241, "预热分钟数异常")
            if r["low"] is not None:
                check(low <= r["low"] <= r["high"] <= high, "辅助分时超出日线")
            if r["close"] is not None:
                check(r["close"] == close, "预热收盘不一致")
            if source == "ten":
                check(r["count"] in (240, 241) and [r["low"], r["high"]] == [low, high]
                      and r["close"] == close and low <= r["ten"] <= high, "预热分时摘要冲突")
    if source == "daily":
        return daily
    history = [(r["day"], r["ten"], r["ten"]) for r in rows]
    ten = starting_states(s["dates"], bars, "ten", history)
    check(ten <= daily, "分时计时超出日线")
    return ten


def signals(s, previous):
    trigger = screen(s, previous)
    clock = s["clock"]
    root = clock["origin"]
    if previous:
        prior = previous["clock"]
        same(root, prior["origin"], "启动历史")
        before = frozenset(prior["after"])
        plain = frozenset(prior["plain_after"])
        first = prior["first"]
    else:
        before = origin(s, root)
        same(root["initial"], sorted(before), "初始计时")
        plain = INITIAL
        first = None
    carried = bool(previous and previous["left"])
    fresh = not carried and trigger != "cash"
    qualified = fresh and before == {0}
    if qualified and not first:
        first = s["day"]
    after = advance(before, trigger)
    check(s["left"] in after and after <= advance(plain, trigger), "开轮计时冲突")
    expected = dict(origin=root, before=sorted(before), after=sorted(after), plain_before=sorted(plain),
                    plain_after=sorted(advance(plain, trigger)), first=first, plain=fresh and plain == {0},
                    potential=trigger, fresh=fresh, conditional=qualified, qualified=qualified, revision=None)
    same(clock, expected, "开轮计时")
    anchor = previous["anchor"] if carried else s["snapshot"][ETF]["close"]
    check(anchor == s["anchor"], "急跌起算价不符")
    confirmed = previous["confirmed"] if carried else False
    if s["mode"] == "dip" and s["left"] == 8:
        history = s["prior"][ETF]
        confirmed = history[-3][0]/anchor * math.prod(b[0]/b[1] for b in history[-2:])-1 > 1e-12
    same(s["confirmed"], confirmed, "恢复确认")
    same(s["exposure"], .5 if s["mode"] == "dip" and not confirmed else 1., "预算比例")
    refill = s["mode"] == "dip" and s["left"] == 8 and confirmed and set(s["opening"]) <= set(s["targets"])
    same(s["refill"], refill, "确认追加")


def quotes(data, refs):
    check(set(data) == set(refs), "报价覆盖错误")
    for code, q in data.items():
        price = finite(q["close"], True)
        volume = finite(q["volume"])
        amount = finite(q["amount"])
        check(q["ref"] == refs[code] and finite(q["ref"], True), code+" 前收不符")
        if volume:
            low = finite(q["low"], True)
            high = finite(q["high"], True)
            check(low <= price <= high and low/2 <= amount/volume <= high*2, code+" 量价矛盾")
            outside = not low-.011 <= amount/volume <= high+.011
        else:
            check(q["low"] == q["high"] == amount == 0, code+" 无量数据错误")
            outside = False
        same(q["outside"], outside, code+" 量价标记")


def opening(s, old):
    day = s["day"]
    refs = {c: q["ref"] for c, q in s["snapshot"].items()}
    quotes(s["snapshot"], refs)
    cash = old["cash"] if old else 50000.
    pos = old["positions"].copy() if old else {}
    due = old["due"].copy() if old else {}
    locks = {c: v for c, v in old["locks"].items() if v[0] > day} if old else {}
    check(set(s["actions"]) <= set(pos), "无持仓权益")
    for c in list(pos):
        entry = s["actions"].get(c)
        if entry is None:
            check(abs(refs[c]-s["prior"][c][-1][0]) < .00001, c+" 持仓权益缺失")
            continue
        check(len(entry) == 6 and entry[0] == pos[c] and abs(entry[1]-refs[c]) < .00001, c+" 权益基础不符")
        extra = entry[2]
        check(type(extra) is int and extra >= 0 and c not in locks, c+" 新增股份不明")
        if extra:
            verify_day(entry[3])
            check(entry[3] >= day, "解锁日期过早")
            pos[c] += extra
            if entry[3] > day:
                locks[c] = [entry[3], extra]
        if finite(entry[4]):
            verify_day(entry[5])
            check(entry[5] >= day, "入账日期过早")
            due[entry[5]] = due.get(entry[5], 0.)+entry[4]
    for pay in sorted(list(due)):
        if pay <= day:
            cash += due.pop(pay)
    free = {c: n-locks.get(c, ["", 0])[1] for c, n in pos.items()}
    same(s["initial"], cash, "期初现金")
    same(s["opening"], pos, "期初持仓")
    same(s["due"], due, "应收")
    same(s["locks"], locks, "冻结股份")
    same(s["refs"], {c: refs[c] for c in set(pos) | set(s["targets"])}, "持仓与目标前收")
    return dict(cash=cash, pos=pos, free=free, exhausted=[], budget=None, orders={})


def ceiling(q, side):
    if side == 1:
        return math.floor(min(q["close"]*101, q["ref"]*109.5)+1e-8)/100
    return math.ceil(max(q["close"]*99, q["ref"]*90.5)-1e-8)/100


def cost(gross):
    return gross*1.00152+max(5., gross*.0003)


def allocation(s, account, data, names, reserve_fn=None):
    cash = account["cash"]
    assets = {c: account["pos"].get(c, 0)*data[c]["close"] for c in s["targets"]}
    held = math.fsum(assets.values())
    nav = cash+held
    if s["refill"]:
        gaps = {c: max(0., nav/5-assets[c]) for c in names}
        total = math.fsum(gaps.values())
        return {c: gap*(cash/total if total > cash else 1.) for c, gap in gaps.items()}
    available = max(0., nav*s["exposure"]-held)
    if reserve_fn is None:
        floors = {c: math.ceil(cost(100*ceiling(data[c], 1))*102+1e-6)/100 for c in sorted(names)}
        required = sum(floors.values())
    else:
        calculated = reserve_fn(data, names)
        floors = calculated[0]
        required = calculated[1]
    if any(data[c]["volume"] == 0 for c in names) or required > available:
        return dict.fromkeys(names, min(nav*.25, available/len(names)))
    result = {}
    for c in sorted(floors, key=floors.get, reverse=True):
        slot = max(floors[c], available/(len(names)-len(result)))
        result[c] = min(nav*.25, slot)
        available -= slot
    return result


def settle(order, q, label, tax, account):
    check(order["last_bar"] == label-1 and label <= order["start"]+10, "撮合分钟不连续")
    order["last_bar"] = label
    code = order["code"]
    side = order["side"]
    remaining = order["qty"]-order["filled"]
    cap = int(q["volume"]*.01)
    units = remaining if cap >= remaining else cap//100*100
    price = q["high"] if side > 0 else q["low"]
    flat = q["low"] == q["high"] and abs(q["close"]/q["ref"]-1) > .045
    if units and not flat and not q["outside"] and (price-order["limit"])*side <= 1e-9:
        value = units*price
        order["gross"] += value
        gross = order["gross"]
        charges = max(.0003*gross, 5.)+gross*(.00152+(tax if side == -1 else 0.))
        fee = charges-order["fees"]
        order["fees"] = charges
        order["filled"] += units
        order["deals"][str(label)] = [units, price, fee]
        if side > 0:
            account["budget"][code] -= value+fee
            check(account["budget"][code] >= -1e-5, "成交超过预算 "+code)
        else:
            account["free"][code] -= units
            check(account["free"][code] >= 0, "可卖数不足 "+code)
        account["cash"] -= value*side+fee
        check(account["cash"] >= -1e-5, "模拟现金不足")
        pos = account["pos"]
        pos[code] = pos.get(code, 0)+units*side
        if not pos[code]:
            del pos[code]
    if label == order["start"]:
        order["cancel"] = order["filled"] < order["qty"]
    if label == order["start"]+10 or order["filled"] == order["qty"]:
        order["closed"] = label+2
        order["final"] = order["filled"]


def issue(s, account, minute, step, buy_at, buyers, reserve_fn=None):
    data = step["quotes"]
    orders = account["orders"]
    pending = {o["code"] for o in orders.values() if o["closed"] is None}
    unsold = set(account["pos"])-set(s["targets"])
    if unsold and minute < (60 if s["targets"] else 100):
        names = unsold-pending
        side = -1
    elif buyers and not pending and not unsold and buy_at <= minute < buy_at+20:
        names = buyers
        side = 1
        if minute == buy_at:
            account["budget"] = allocation(s, account, data, names, reserve_fn)
        if account["budget"] is None:
            return []
    else:
        return []
    issued = []
    reserved = 0.
    for code in sorted(names):
        if code in account["exhausted"] or any(o["code"] == code and o["filled"] < o["qty"]
                and minute-o["start"] <= 5 for o in orders.values()):
            continue
        q = data[code]
        if not q["volume"]:
            continue
        price = ceiling(q, side)
        if side == 1:
            room = account["budget"][code]
            # Solve the lot count directly from limit cost including the minimum fee.
            want = int(room/(price*100))*100
            while want > 0 and cost(want*price) > room:
                want -= 100
            if not want:
                account["exhausted"].append(code)
                continue
        else:
            want = min(account["free"][code], account["pos"][code])
        cap = int(q["volume"]*.01)
        qty = want if want <= cap else cap//100*100
        if not qty:
            continue
        check(not q["outside"], "申请用量额不符 "+code)
        key = "I"+s["day"]+str(minute)+code
        issued.append(key)
        if side == 1:
            reserved += cost(qty*price)
        book = step["books"][code]
        check(book["side"] == side and book["status"] in ("ok", "unknown", "time"), "盘口方向或标记不符")
        orders[key] = dict(key=key, code=code, qty=qty, start=minute, side=side, limit=price,
                           price_check={k: v for k, v in book.items() if k != "depth"},
                           filled=0, fees=0., gross=0., cancel=False, deals={}, system="", closed=None,
                           last_bar=minute-1, final=None)
    check(reserved <= account["cash"]+1e-5, "申请超出资金")
    return issued


def check_time(day, minute, step):
    expected = dt.datetime.strptime(day, "%Y%m%d")+dt.timedelta(minutes=569+minute)
    dates = [stamp(step[k]) for k in ("start", "end", "at")]
    check(dates == sorted(dates) and expected <= dates[0] and dates[-1] < expected+dt.timedelta(minutes=1),
          str(minute)+" 取价或决定跨窗")
    check(step["label"] == (expected-dt.timedelta(minutes=1)).strftime("%Y%m%d%H%M00"),
          str(minute)+" 取价分钟不符")


def check_book(row, q, side, at):
    check(row["side"] == side, "盘口方向不符")
    status = row["status"]
    if status == "unknown":
        check(isinstance(row["error"], str) and set(row) == {"status", "side", "error"}, "盘口异常记录不符")
        return
    when = dt.datetime.strptime(row["timetag"], "%Y%m%d %H:%M:%S")
    same(row["lag"], (at-when).total_seconds(), "盘口延迟")
    valid = when <= at and when.replace(second=0) == at.replace(second=0, microsecond=0)
    same(status, "ok" if valid else "time", "盘口时间分类")
    check(row["reference_yuan"] == q["ref"] and row["minute_volume"] == q["volume"], "盘口参照不符")
    same(row["limit"], round(ceiling(q, side)*100), "盘口限价")
    identifiers = ["ask", "bid"] if side > 0 else ["bid", "ask"]
    fallback = "last" if row["volume"] else "ref"
    source = next((k for k in identifiers if row[k]), fallback)
    ref = round(q["ref"]*100)
    base = ref if source == "ref" else row[source]
    check(source == row["source"] and base == row["base"] and base > 0, "盘口基准价不符")
    if valid:
        edge = max(base+10, (base*102+50)//100) if side > 0 else max(1, min(base-10, (base*98+50)//100))
        same(row["edge"], edge, "盘口范围")
        same(row["margin"], (edge-row["limit"])*side, "盘口余量")


def transactions(s, state, reserve_fn=None):
    day = s["day"]
    tax = .001 if day < "20230828" else .0005
    same(s["sell_extra"], tax, "模拟卖出费率")
    targets = set(s["targets"])
    buy_at = 60 if set(s["opening"])-targets else 41
    buyers = targets if s["refill"] else targets-set(s["opening"])
    orders = state["orders"]
    used = set()
    last = 39
    while True:
        pending = [orders[k] for k in sorted(orders) if orders[k]["closed"] is None]
        selling = set(state["pos"])-targets
        if selling:
            active = last < (59 if targets else 99)
        else:
            active = (buyers-set(state["exhausted"]) and last < buy_at+19
                      and (last < buy_at or state["budget"] is not None))
        if not pending and not active:
            break
        last += 1
        check(last <= 111, "模拟超时")
        label = last-2
        examined = [o for o in pending if o["start"] <= label]
        if not examined and (last > 99 or (last < buy_at and not selling)):
            continue
        key = str(last)
        used.add(key)
        check(key in s["evidence"], key+" 缺少模拟分钟")
        step = s["evidence"][key]
        check_time(day, last, step)
        quotes(step["quotes"], s["refs"])
        check(set(step["books"]) == set(s["refs"]), "盘口标记缺项")
        for code, q in step["quotes"].items():
            check_book(step["books"][code], q, 1 if code in targets else -1, stamp(step["end"]))
        same(step["examined"], [o["key"] for o in examined], key+" 待核成交")
        for o in examined:
            settle(o, step["quotes"][o["code"]], label, tax, state)
        issued = issue(s, state, last, step, buy_at, buyers, reserve_fn) if last <= 99 else []
        same(step["issued"], issued, key+" 申请")
        same(step["cash"], state["cash"], key+" 分钟现金")
        same(step["positions"], state["pos"], key+" 分钟持仓")
    check(used == set(s["evidence"]), "多余模拟分钟")
    check(set(orders) == set(s["orders"]), "申请集合不符")
    for key, expected in orders.items():
        actual = {k: v for k, v in s["orders"][key].items() if k != "depth_check"}
        same(actual, expected, key)
    same(s["last"], last, "终点分钟")
    same(s["positions"], state["pos"], "期末模拟股数")
    for field in ("budget", "cash", "exhausted", "free"):
        same(s[field], state[field], field)
    return orders


def examine(s, old):
    check(s["done"] is True and s["halt"] == "" and s["missed"] == [], "模拟当天未完成或已漏窗")
    signals(s, old)
    account = opening(s, old)
    orders = list(transactions(s, account).values())
    return dict(day=s["day"], mode=s["mode"], fresh=int(s["clock"]["fresh"]),
                qualified=int(s["clock"]["qualified"]), refill=int(s["refill"]),
                steps=len(s["evidence"]), requests=len(orders), fills=sum(len(o["deals"]) for o in orders),
                unfilled=sum(not o["filled"] for o in orders),
                partial=sum(0 < o["filled"] < o["qty"] for o in orders), split=sum(len(o["deals"]) > 1 for o in orders),
                recorded_books=sum(o["price_check"]["status"] == "ok" for o in orders),
                off_time=sum(o["price_check"]["status"] == "time" for o in orders),
                fees=math.fsum(o["fees"] for o in orders), actions=len(s["actions"]),
                due=math.fsum(s["due"].values()), cash=account["cash"], held=len(account["pos"]))


def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)


def invalid(value):
    raise ValueError("非有限数值 "+value)


def inspect(records):
    previous = None
    for name, raw in records:
        try:
            s = parse(raw)
            check(name == s["day"]+".json", "文件名与日期不一致")
            row = examine(s, previous)
            row["digest"] = sha256(raw).hexdigest()
            yield row
            previous = s
        except (KeyError, IndexError, TypeError, ValueError, ArithmeticError, AttributeError) as error:
            raise ValueError(name+" "+str(error)) from error


def review(folder):
    files = sorted(folder.glob("*.json"))
    check(files, "没有模拟记录")
    rows = list(inspect((f.name, f.read_bytes()) for f in files))
    check(files == sorted(folder.glob("*.json")), "核对期间文件列表变动")
    for f, r in zip(files, rows):
        check(sha256(f.read_bytes()).hexdigest() == r["digest"], f.name+" 核对期间有修改")
    totals = {k: sum(r[k] for r in rows) for k in ("fresh", "qualified", "steps", "requests", "fills", "unfilled", "partial",
                                                 "split", "actions", "recorded_books", "off_time")}
    return dict(result="所给模拟记录内部核对一致", start=rows[0]["day"], days=len(rows), totals=totals,
                fees=round(math.fsum(r["fees"] for r in rows), 6), last=rows[-1],
                warning="仅核对已有日期文件，不能证明首尾完整、行情真实、预热明细、权益来源、盘口深度、排队或实际成交。")


def main():
    parser = argparse.ArgumentParser(description="核对V291已结束的连续本机模拟记录，仅读")
    parser.add_argument("folder", type=Path, nargs="?", default=Path.home()/"Impulse291"/"PAPER")
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.folder), ensure_ascii=False, allow_nan=False, indent=2))
    except (ValueError, OSError, ArithmeticError) as error:
        print("无法核实 "+str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
