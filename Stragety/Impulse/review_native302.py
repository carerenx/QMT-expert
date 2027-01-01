# -*- coding: utf-8 -*-
# python -X utf8 Stragety/Impulse/review_native302.py [日期目录]。见V302.md。只读完整模拟账。
# 重算原105股信号、逐日计时、模拟申请、持仓和资金。原始分钟真实性与外部成交无法由日期文件核实。
import argparse
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
import json
import math
from pathlib import Path

from paper_clock289 import ETF, INITIAL, advance, check, finite, screen
from paper_review296 import opening, parse, same, stamp, transactions
from prior_clock290 import starting_states


def seed(s):
    root = s["clock"]["origin"]
    day = s["day"]
    dates = s["dates"]
    prices = s["prior"][ETF]
    info = root["minute"]
    check(day == root["day"] == info["day"], "起点不符")
    status = info["status"]
    check(status in ("not_read", "unavailable", "late", "ok", "missing", "conflict"), "预热状态未知")
    if status != "not_read":
        a = stamp(info["start"])
        b = stamp(info["end"])
        check(day+"0935" <= a.strftime("%Y%m%d%H%M") < day+"1000", "预热起点不符")
        if status != "late":
            check(a <= b and b.strftime("%Y%m%d%H%M") < day+"1000", "预热跨窗")
    if root["source"] == "none":
        check(root["reason"] in ("no_daily", "conflict") and not root["used"] and not root["needed"],
              "无辅助计时的原因不符")
        return INITIAL
    check(root["reason"] == status != "conflict", "有冲突仍使用辅助历史")
    check(len(root["bounds"]) == 11, "日线不足")
    ranges = [(d, b[0], b[1]) for d, b in zip(dates[-11:], root["bounds"])]
    broad = starting_states(dates, prices, "daily", ranges)
    rows = info.get("rows", [])
    if rows:
        check(status in ("ok", "missing") and [r["day"] for r in rows] == dates[-11:], "日期不符")
    check(status != "ok" or len(rows) == 11, "缺完整分钟")
    ratios = [x[0]/x[1] for x in prices]
    result = {0}
    needed = []
    used = []
    valid_count = 0
    for i, record in enumerate(ranges):
        j = i+9
        ref = prices[j][1]
        long = math.prod(ratios[j-9:j])
        short = math.prod(ratios[j-2:j])

        def remain(low, high):
            choices = set()
            if long*(low/ref) <= .96+1e-12:
                choices.add(i+1)
            if i >= 9 and long*(high/ref) >= .96-1e-12 and short*(high/ref) >= 1.025-1e-12:
                choices.add(i-8)
            return choices

        low = record[1]
        high = record[2]
        parts = remain(low, high)
        if parts:
            needed.append(record[0])
        if rows:
            row = rows[i]
            count = row["count"]
            check(type(count) is int and 0 <= count <= 241 and type(row["grid"]) is bool, "时标数量")
            if count:
                check(low <= row["low"] <= row["high"] <= high, "超出日高低")
            else:
                check(all(row[k] is None for k in ("low", "high", "close", "ten", "ten_volume")), "空日有价格")
            if row["close"] is not None:
                check(row["close"] == prices[j][0], "收盘不同")
            volume = row["ten_volume"]
            check((volume is None) == (row["ten"] is None), "十点量价缺项")
            if volume is not None:
                check(type(volume) in (int, float) and finite(volume) >= 0 and
                      row["low"] <= row["ten"] <= row["high"], "十点量价不符")
            if row["grid"]:
                check(count in (240, 241) and row["low"] == low and row["high"] == high and
                      row["close"] == prices[j][0] and volume is not None, "整日摘要不符")
                if volume > 0:
                    valid_count += 1
                    if parts:
                        used.append(record[0])
                        parts = remain(row["ten"], row["ten"])
            else:
                check(count < 241, "时标完整性不符")
        result.update(parts)
    source = "ten" if valid_count == 11 else "mixed" if used else "daily"
    check((valid_count == 11) == (status == "ok"), "整批状态与逐日证据不一致")
    check(source == root["source"] and used == root["used"] and needed == root["needed"], "核对日期不同")
    check(result <= broad, "收紧超出日线范围")
    return frozenset(result)


def cent_reserves(data, names):
    # Independently compute the original per-name ceiling using decimal yuan.
    floors = {}
    for c in sorted(names):
        quote = data[c]
        price = min(Decimal(str(quote["close"]))*101, Decimal(str(quote["ref"]))*Decimal("109.5"))
        gross = price.to_integral_value(rounding=ROUND_FLOOR)
        required = gross*Decimal("1.00152")+max(Decimal("5"), gross*Decimal("0.0003"))
        fen = (required*102+Decimal("0.000001")).to_integral_value(rounding=ROUND_CEILING)
        floors[c] = fen/100
    return {c: float(v) for c, v in floors.items()}, float(sum(floors.values()))


def examine(s, previous):
    check(s["done"] is True and not s["halt"] and not s["missed"], "本日未完整结束")
    trigger = screen(s, previous)
    clock = s["clock"]
    if previous:
        last = previous["clock"]
        same(clock["origin"], last["origin"], "启动证据")
        before = frozenset(last["after"])
        plain = frozenset(last["plain_after"])
        first = last["first"]
    else:
        before = seed(s)
        same(clock["origin"]["initial"], sorted(before), "初始计时")
        plain = INITIAL
        first = None
    carried = bool(previous and previous["left"])
    fresh = not carried and trigger != "cash"
    qualified = fresh and before == {0}
    if qualified and not first:
        first = s["day"]
    after = advance(before, trigger)
    check(s["left"] in after and after <= advance(plain, trigger), "持有期冲突")
    units = {}
    if "reserve_unit" in clock:
        units["reserve_unit"] = "fen"
    elif previous and "reserve_unit" in previous["clock"]:
        raise ValueError("日账预留口径倒退")
    same(clock, dict(origin=clock["origin"], before=sorted(before), after=sorted(after), plain_before=sorted(plain),
                     plain_after=sorted(advance(plain, trigger)), first=first, plain=fresh and plain == {0},
                     potential=trigger, fresh=fresh, conditional=qualified, qualified=qualified, revision=None, **units),
         "开轮计时")
    anchor = previous["anchor"] if carried else s["snapshot"][ETF]["close"]
    same(s["anchor"], anchor, "起算价")
    confirmed = previous["confirmed"] if carried else False
    if s["mode"] == "dip" and s["left"] == 8:
        bars = s["prior"][ETF]
        confirmed = bars[-3][0]/anchor*math.prod(r[0]/r[1] for r in bars[-2:])-1 > 1e-12
    same(s["confirmed"], confirmed, "恢复确认")
    same(s["exposure"], .5 if s["mode"] == "dip" and not confirmed else 1., "仓位")
    same(s["refill"], s["mode"] == "dip" and s["left"] == 8 and confirmed and
         set(s["opening"]) <= set(s["targets"]), "追加")
    account = opening(s, previous)
    orders = transactions(s, account, cent_reserves if units else None)
    return len(orders), sum(len(o["deals"]) for o in orders.values())


def review(folder):
    files = sorted(folder.glob("*.json"))
    check(files, "没有完整的V302日期文件")
    previous = None
    orders = 0
    fills = 0
    seen = []
    for path in files:
        try:
            raw = path.read_bytes()
            seen.append(sha256(raw).digest())
            s = parse(raw)
            check(path.name == s["day"]+".json", "日期不符")
            stats = examine(s, previous)
            orders += stats[0]
            fills += stats[1]
            previous = s
        except (ArithmeticError, KeyError, AttributeError, IndexError, ValueError, TypeError) as exc:
            raise ValueError(path.name+" "+str(exc)) from exc
    check(files == sorted(folder.glob("*.json")) and all(sha256(f.read_bytes()).digest() == sig
          for f, sig in zip(files, seen)), "核对期间记录变化")
    root = previous["clock"]["origin"]
    return dict(start=root["day"], end=previous["day"], days=len(files), orders=orders, fills=fills,
                cash=round(previous["cash"], 6), first=previous["clock"]["first"], needed=root["needed"],
                used=root["used"], result="给定的模拟记录内部一致，不能证明行情真实、首尾完整或实际可成交。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V302本机模拟账只读复核")
    parser.add_argument("folder", type=Path, nargs="?", default=Path.home()/"Impulse302"/"PAPER")
    try:
        print(json.dumps(review(parser.parse_args().folder), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))
