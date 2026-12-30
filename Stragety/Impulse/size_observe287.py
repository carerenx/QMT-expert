# -*- coding: utf-8 -*-
# python -X utf8 size_observe287.py <OBSERVE目录> YYYYMMDD --cash 50000 --flat
# 已有股数用 --held 代码=股数 逐只替代 --flat。需同目录review_observe286.py，见V287.md。
# 首批前给定策略可用额和留仓股数，按普通10:09或换仓10:28分时独立核算，追加按缺口。无交易功能。
import argparse
from decimal import Decimal
import json
import math
from pathlib import Path
import sys

from review_observe286 import check, date_key, parse, read_batch, reserved, screen


def calculate(info, quotes, cash, held):
    check(type(cash) is Decimal and cash.is_finite() and cash >= 0, "可用额无效")
    names = info["targets"]
    check(len(names) == len(set(names)) == 5 and info["mode"] in ("jump", "dip"), "当天没有五个目标")
    check(set(held) <= set(names), "仍有非目标持股，不能按旧股已结清计算")
    check(all(type(qty) is int and qty > 0 for qty in held.values()), "股数应为正整数")
    check(info["fresh"] or info["refill"], "非新信号或追加日")
    check(set(quotes) == set(names), "分时名单不符")
    prices = {}
    values = {}
    for c in names:
        q = quotes[c]
        check(not q["outside"], "请核实量额 "+c)
        px = Decimal(str(q["close"]))
        values[c] = px*held.get(c, 0)
        prices[c] = int(min(px*101, Decimal(str(q["ref"]))*Decimal("109.5")))
        check(prices[c] > 0, "限价无效 "+c)
    stock = sum(values.values())
    nav = cash+stock
    if info["refill"]:
        gaps = {c: max(Decimal(0), nav/5-values[c]) for c in names}
        total = sum(gaps.values())
        scale = min(Decimal(1), cash/total) if total else Decimal(0)
        budgets = {c: gaps[c]*scale for c in names}
    else:
        free_names = sorted(set(names)-set(held))
        check(free_names, "目标已全持有，无普通首批")
        left = max(Decimal(0), nav/(2 if info["mode"] == "dip" else 1)-stock)
        budgets = dict.fromkeys(free_names, left/len(free_names))
        floor = {c: Decimal(math.ceil(reserved(Decimal(prices[c]))*102+Decimal(".000001")))/100
                 for c in free_names}
        if sum(floor.values()) <= left and all(quotes[c]["volume"] for c in free_names):
            for i, code in enumerate(sorted(free_names, key=lambda c: (-floor[c], c))):
                budgets[code] = max(floor[code], left/(len(free_names)-i))
                left -= budgets[code]
        budgets = {c: min(v, nav/4) for c, v in budgets.items()}
    result = {}
    used = Decimal(0)
    for c in names:
        cap = int(quotes[c]["volume"])//10000*100
        slot = budgets.get(c, Decimal(0))
        lot = Decimal(prices[c])
        lots = min(cap//100, int(slot//lot))
        while lots and reserved(lot*lots) > slot:
            lots -= 1
        if lots:
            used += reserved(lot*lots)
        if c not in budgets:
            reason = "已有持仓"
        elif not lots:
            reason = "、".join(x for x in ("容量" if not cap else "", "预算" if reserved(lot) > slot else "") if x)
        else:
            reason = ""
        result[c] = dict(held=held.get(c, 0), budget=float(slot), capacity=cap, limit_cents=prices[c],
                         qty=lots*100, reason=reason)
    check(used <= cash+Decimal(".00001"), "合计超可用额")
    return result


def estimate(state, info, cash, held):
    key = "1029" if info["rotation"] else "1010"
    label = "1028" if info["rotation"] else "1009"
    issues = []
    quotes = read_batch(state, key, info["targets"], label, issues)
    check(quotes and not issues, "首批分时不可用 "+" ".join(issues))
    return calculate(info, quotes, cash, held)


def positions(items):
    result = {}
    for item in items:
        parts = item.split("=")
        check(len(parts) == 2, "持仓格式须为代码=股数")
        code = parts[0]
        count = parts[1]
        check(len(code) == 6 and code.isdigit() and code not in result, "重复或无效的代码")
        check(count.isdigit() and int(count) > 0, "无效的持仓股数")
        result[code] = int(count)
    return result


def records(folder, day):
    date_key(day)
    check(folder.is_dir() and not folder.name.upper().startswith("LIVE"), "请指定观察目录")
    previous = None
    for path in sorted(folder.glob("????????.json")):
        if not path.stem.isascii() or not path.stem.isdigit() or path.stem > day:
            continue
        check(path.is_file() and not path.is_symlink(), "仅接受普通日期文件")
        state = parse(path.read_bytes())
        check(state["day"] == path.stem, "文件名日期不符")
        info = screen(state, previous)
        if path.stem == day:
            return state, info
        previous = state
    raise ValueError("指定日缺失")


def main():
    parser = argparse.ArgumentParser(description="仅离线核算。假定已核清所有在途委托及成交，输入首批前策略可用余额。")
    parser.add_argument("folder", type=Path)
    parser.add_argument("day")
    parser.add_argument("--cash", required=True, help="策略净可用额，单位元，已剔除闲置资金和冻结款")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--held", action="append", help="保留仓位，代码=股数，多只重复此参数")
    group.add_argument("--flat", action="store_true", help="已核实实际空仓")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        held = positions(args.held or [])
        data = records(args.folder, args.day)
        info = data[1]
        rows = estimate(data[0], info, Decimal(args.cash), held)
        time = "10:29" if info["rotation"] else "10:10"
        kind = "追加" if info["refill"] else "换仓" if info["rotation"] else "新建"
        if args.json:
            print(json.dumps(dict(day=args.day, time=time, kind=kind, rows=rows), ensure_ascii=False, allow_nan=False))
        else:
            print(args.day, time, kind, "仅核算首批，不表示可成交。假定原有委托及成交均已核清。")
            print("代码     留仓股数     预算元  容量股  试算限价元  试算股数  零股原因")
            for code, item in rows.items():
                print(f"{code} {item['held']:8d} {item['budget']:10.2f} {item['capacity']:7d} "
                      f"{item['limit_cents']/100:10.2f} {item['qty']:9d}  {item['reason']}")
        return 0
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, OSError, IndexError) as error:
        print("无法核算", error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
