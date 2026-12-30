# -*- coding: utf-8 -*-
# python -X utf8 review_observe286.py <OBSERVE目录>。仅核对V284默认观察文件，见V286.md。
# 从连续日历和原始行情独立重算两列、持有期、十点决定及空仓首批。无行情或交易接口。
import argparse
import datetime as dt
from decimal import Decimal
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import statistics
import sys


ETF = "510300"
POOL = "4c05075ac19f727ee34efebcf188b0dd0a3b1492aa2686728d2d0d8e479faa70"
DIRECTIONS = ("dip", "jump")


def check(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items):
    result = dict(items)
    check(len(items) == len(result), "JSON字段重复")
    return result


def invalid(_):
    raise ValueError("不允许非有限数")


def parse(raw):
    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=invalid)


def num(x, positive=False):
    check(type(x) in (float, int) and math.isfinite(x) and (x > 0 if positive else x >= 0), "量价或金额无效")
    return x


def same(value, expected, field):
    if type(expected) is float:
        ok = type(value) in (float, int) and abs(value-expected) <= 1e-8
    else:
        ok = type(value) is type(expected) and value == expected
    check(ok, field+" 不一致")


def stamp(text):
    value = dt.datetime.fromisoformat(text)
    check(value.tzinfo is None, "仅核对交易端本地时间")
    return value


def date_key(day):
    result = dt.datetime.strptime(day, "%Y%m%d")
    check(result.strftime("%Y%m%d") == day and result.weekday() < 5 and day >= "20200101", "日期不符")


def validate_quote(quote):
    num(quote["ref"], True)
    num(quote["close"], True)
    check(bool(num(quote["amount"])) == bool(num(quote["volume"])), "量额矛盾")
    check(type(quote["outside"]) is bool, "缺少量额标志")


def screen(state, previous):
    day = state["day"]
    dates = state["dates"]
    history = state["prior"]
    quotes = state["snapshot"]
    check(state["run"] == "OBSERVE" and not state["orders"] and not state["positions"]
          and not state["opening"] and not state["halt"] and state["capital"] == 50000, "只接受默认空仓观察文件")
    date_key(day)
    check(len(dates) == 20 and dates == sorted(set(dates)) and dates[-1] < day, "历史日期不完整")
    for date in dates:
        date_key(date)
    if previous:
        check(dates == previous["dates"][1:]+[previous["day"]], "交易日历中断或错位")
    else:
        check("exit_watch" not in state, "缺少上日观察文件")
    start = stamp(state["decision_start"])
    end = stamp(state["captured"])
    check(start <= end and day+"1002" <= start.strftime("%Y%m%d%H%M")
          and end.strftime("%Y%m%d%H%M") < day+"1005", "十点决策跨窗")
    stocks = sorted(set(history)-{ETF})
    check(len(history) == 106 and set(history) == set(quotes)
          and sha256(" ".join(stocks).encode()).hexdigest() == POOL, "原105与510300不全")
    revisions = 0
    liquid = []
    allowed = set()
    ratios = {}
    for code in stocks+[ETF]:
        bars = history[code]
        check(len(bars) == 20 and all(len(x) == 3 for x in bars), code+" 日线缺失")
        if previous and bars[:19] != previous["prior"][code][1:]:
            revisions += 1
        values = [num(x[0], True)/num(x[1], True) for x in bars]
        ratios[code] = values
        turnover = statistics.median(num(x[2]) for x in bars)
        q = quotes[code]
        validate_quote(q)
        move = q["close"]/q["ref"]-1
        check(abs(move) < .12 and all(abs(x-1) < .12 for x in values), code+" 参考价异常")
        if code != ETF and turnover >= 1e8:
            liquid.append(code)
            if 3 < q["close"] < 90 and q["volume"] > 0 and abs(move) < .093:
                allowed.add(code)
    check(quotes[ETF]["volume"] > 0, "510300无量")
    score = {c: statistics.stdev(map(math.log, ratios[c])) for c in liquid}
    momentum = {c: math.prod(ratios[c][:10]) for c in liquid}
    rankings = {k: sorted(liquid, key=lambda c: (-table[c], c))
                for k, table in (("dip", score), ("jump", momentum))}
    groups = {k: [c for c in values if c in allowed][:5] for k, values in rankings.items()}
    watch = set()
    for side in DIRECTIONS:
        watch.update(rankings[side][:10])
        watch.update(groups[side])
    anchor = quotes[ETF]["close"]
    today = anchor/quotes[ETF]["ref"]
    long_move = math.prod(ratios[ETF][-9:])*today-1
    short_move = math.prod(ratios[ETF][-2:])*today-1
    mode = "dip" if long_move < -.04 else "jump" if short_move > .025 else "cash"
    trigger = mode
    confirmed = False
    carrying = previous and previous["left"] > 0
    if carrying:
        mode = previous["mode"]
        left = previous["left"]-1
        targets = previous["targets"]
        anchor = previous["anchor"]
        confirmed = previous["confirmed"]
        if mode == "dip" and left == 8:
            confirmed = history[ETF][-3][0]/anchor * math.prod(ratios[ETF][-2:])-1 > 1e-12
    else:
        if not allowed:
            mode = "cash"
        left = {"cash": 0, "dip": 11, "jump": 2}[mode]
        targets = groups.get(mode, [])
        check(mode == "cash" or len(targets) == 5, "十点候选不足五只")
    exits = [c for c in previous["targets"] if c not in targets] if previous else []
    expected = dict(mode=mode, left=left, targets=targets, confirmed=confirmed, eligible=len(allowed),
                    long_move=long_move, short_move=short_move, anchor=anchor,
                    exposure=.5 if mode == "dip" and not confirmed else 1.,
                    refill=mode == "dip" and left == 8 and confirmed,
                    refs={c: quotes[c]["ref"] for c in targets})
    if previous:
        expected["exit_watch"] = exits
    for field, value in expected.items():
        same(state[field], value, field)
    return dict(day=day, trigger=trigger, mode=mode, left=left, targets=targets, eligible=len(allowed),
                fresh=bool(targets and not carrying), refill=expected["refill"], exits=exits,
                rotation=bool(targets and exits), groups=groups, revisions=revisions,
                codes=targets or [ETF]+sorted(watch), duration=(end-start).total_seconds(),
                outside=sum(q["outside"] for q in quotes.values()))


def reserved(gross):
    return gross*Decimal("1.00152")+max(Decimal(5), gross*Decimal("0.0003"))


def terms(names, mode, quotes):
    """Decimal yuan budget, prices in cents, capacity and sizes in shares."""
    remaining = Decimal(25000 if mode == "dip" else 50000)
    prices = {}
    floor = {}
    for c in names:
        q = quotes[c]
        prices[c] = int(min(Decimal(str(q["close"]))*101, Decimal(str(q["ref"]))*Decimal("109.5")))
        check(prices[c] > 0, "限价无效")
        floor[c] = Decimal(math.ceil(reserved(Decimal(prices[c]))*102+Decimal("0.000001")))/100
    slots = dict.fromkeys(names, remaining/5)
    if sum(floor.values()) <= remaining and all(quotes[c]["volume"] for c in names):
        for i, c in enumerate(sorted(names, key=lambda c: (-floor[c], c))):
            slots[c] = max(floor[c], remaining/(5-i))
            remaining -= slots[c]
    rows = {}
    for c in names:
        slot = min(slots[c], Decimal(12500))
        cap = int(quotes[c]["volume"])//10000*100
        lot = Decimal(prices[c])
        count = int(slot//lot)
        while count and reserved(lot*count) > slot:
            count -= 1
        rows[c] = dict(qty=min(cap, count*100), limit=prices[c], capacity=cap, budget=float(slot))
    return rows

def read_batch(state, key, codes, label, issues):
    batch = state.get("reads", {}).get(key) if key in ("1010", "1011") else state.get(
        "exit_read" if key == "1009" else "rotation_read")
    if not batch or batch.get("status") != "ok":
        issues.append(key+" 缺失或失败")
        return None
    start = stamp(batch["start"])
    end = stamp(batch["end"])
    expected = state["day"]+key
    check(start <= end and start.strftime("%Y%m%d%H%M") == end.strftime("%Y%m%d%H%M") == expected
          and batch["label"] == state["day"]+label+"00", key+" 采集或标签时间异常")
    quotes = batch["quotes"]
    check(batch["codes"] == codes and set(quotes) == set(codes), key+" 名单不符")
    for code in codes:
        q = quotes[code]
        validate_quote(q)
        if q["ref"] != state["snapshot"][code]["ref"]:
            issues.append(key+" 参考价变化 "+code)
        if q["outside"]:
            issues.append(key+" 量额待查 "+code)
    return quotes


def compare_rows(rows, actual, field):
    check(set(rows) == set(actual), field+" 名单不符")
    for code, terms_row in rows.items():
        for key, value in terms_row.items():
            same(actual[code][key], value, field+" "+code+" "+key)


def verify_preview(state, info, first, second, issues):
    preview = state["preview"]
    if not info["fresh"]:
        check(preview is None, "非新信号日出现首批")
        return None
    if not first:
        check(preview is None, "缺少首读却有首批")
        return None
    check(preview and preview["quotes"] == first and preview["at"] == state["reads"]["1010"]["end"],
          "首批与首读不符")
    rows = terms(info["targets"], info["mode"], first)
    expected = [c for c in sorted(rows) if rows[c]["qty"]]
    same([o["code"] for o in preview["orders"]], expected, "首批代码顺序")
    check(set(state["budget"]) == set(rows), "首批预算名单不符")
    for c, r in rows.items():
        same(state["budget"][c], r["budget"], "预算 "+c)
        if not r["qty"]:
            issues.append("无整手试算量 "+c)
    for o in preview["orders"]:
        code = o["code"]
        check(o["start"] == 41 and o["side"] == 1 and not o["filled"] and o["final"] is None
              and o["key"] == "I"+state["day"]+"41"+code, "试算标识或状态异常 "+code)
        same(o["qty"], rows[code]["qty"], "股数 "+code)
        same(o["limit"], rows[code]["limit"]/100., "限价 "+code)
    if second and all(a["ref"] == second[c]["ref"] for c, a in first.items()):
        new = terms(info["targets"], info["mode"], second)
        changes = {c: [rows[c]["qty"], new[c]["qty"]] for c in rows if rows[c]["qty"] != new[c]["qty"]}
        same(state["reads"]["1011"]["qty_changes"], changes, "复读股数")
    return rows


def audit(state, previous=None):
    info = screen(state, previous)
    issues = []
    if info["revisions"]:
        issues.append("重叠日线有修订")
    if info["outside"]:
        issues.append("十点量额待查")
    if info["exits"]:
        read_batch(state, "1009", info["exits"], "1008", issues)
    first = read_batch(state, "1010", info["codes"], "1009", issues)
    second = read_batch(state, "1011", info["codes"], "1009", issues)
    if info["rotation"]:
        read_batch(state, "1029", info["targets"], "1028", issues)
    rows = verify_preview(state, info, first, second, issues)
    checked = 0
    if first and info["mode"] == "cash":
        drills = state["reads"]["1010"]["drills"]
        for side in DIRECTIONS:
            names = info["groups"][side]
            drill = drills[side]
            same(drill["names"], names, "演练 "+side)
            if drill["status"] != "ok":
                issues.append(side+" 演练未完成 "+drill["status"])
                continue
            check(len(names) == 5, "不足五只仍有演练结果")
            compare_rows(terms(names, side, first), drill["rows"], "演练 "+side)
            checked += 1
    changed = []
    if first and second:
        for code, point in first.items():
            keys = [f for f in ("close", "amount", "volume", "ref") if point[f] != second[code][f]]
            if keys:
                changed.append(code)
        same(sorted(state["reads"]["1011"]["changed"]), sorted(changed), "复读变化名单")
        if changed:
            issues.append("两次读取同一标签有变化")
    unverified = 0
    for name in ("1010", "1011"):
        book = state.get("reads", {}).get(name, {}).get("book", {})
        for code in set(info["codes"])-{ETF}:
            point = book.get(code, {})
            if point.get("status") != "ok" or "depth" not in point:
                unverified += 1
    info.update(drills=checked, changed=changed, trial=rows, missing_book=unverified, issues=issues)
    return info


def review(folder):
    check(folder.is_dir() and not folder.name.upper().startswith("LIVE"), "请指定只读观察目录")
    paths = sorted(p for p in folder.iterdir() if re.fullmatch(r"[0-9]{8}\.json", p.name))
    check(paths, "没有日期观察文件")
    previous = None
    for p in paths:
        try:
            check(not p.is_symlink() and p.is_file(), "不是普通观察文件")
            raw = p.read_bytes()
            state = parse(raw)
            check(state["day"] == p.stem, "文件名日期不符")
            info = audit(state, previous)
            info["sha256"] = sha256(raw).hexdigest()
            previous = state
            yield info
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, IndexError, OSError) as error:
            raise ValueError(p.name+" "+str(error)) from error


def main():
    parser = argparse.ArgumentParser(description="独立核对V284默认观察目录。只读，无交易功能。")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--json", action="store_true", help="按日输出JSON行")
    args = parser.parse_args()
    count = 0
    warnings = 0
    try:
        for info in review(args.folder):
            count += 1
            warnings += bool(info["issues"] or info["missing_book"])
            if args.json:
                print(json.dumps(info, ensure_ascii=False, allow_nan=False))
                continue
            print(info["day"], "计算复核相符", info["mode"], "剩余", info["left"],
                  "目标", " ".join(info["targets"]) or "空", "演练", info["drills"],
                  "两次买入盘口缺失或未齐", info["missing_book"], "更改", " ".join(info["changed"]) or "无")
            if info["trial"]:
                print("空仓5万元试算股数", " ".join(c+"="+str(r["qty"]) for c, r in info["trial"].items()))
            if info["issues"]:
                print("待查", "，".join(info["issues"]))
            print("SHA256", info["sha256"])
    except (ValueError, OSError) as error:
        print("核对中止", error, file=sys.stderr)
        return 2
    if not args.json:
        print(count, "日计算复核，含待查记录", warnings, "日。无法证明原始行情、实际持仓或成交。")
    return int(warnings > 0)


if __name__ == "__main__":
    sys.exit(main())
