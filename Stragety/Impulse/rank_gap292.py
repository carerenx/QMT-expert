# -*- coding: utf-8 -*-
# 离线核查 python -I -B -S -X utf8 Stragety/Impulse/rank_gap292.py 文件.json。见V292.md。
# 原105十点资料缺失时，按已知20日排名、已见资格及经核参考价判断前五顺序是否唯一。
# 仅核查假设可重评时的排序，不接行情或账户，不生成模拟申请，不推进账本。
import argparse
import datetime as dt
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import sys


ETF = "510300"
POOL = "4c05075ac19f727ee34efebcf188b0dd0a3b1492aa2686728d2d0d8e479faa70"


def require(ok, text):
    if not ok:
        raise ValueError(text)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "JSON键重复")
    return obj


def number(value, positive=False):
    require(type(value) in (int, float) and math.isfinite(value) and (value > 0 if positive else value >= 0),
            "无效数值")
    return value


def valid_date(value):
    d = dt.datetime.strptime(value, "%Y%m%d")
    require(d.strftime("%Y%m%d") == value and d.weekday() < 5 and value >= "20200101", "交易日期不符")


def possible(ref):
    # Equality and values indistinguishable at machine precision stay unresolved.
    base = number(ref, True)
    return base*1.093 >= 3.-1e-10 and base*.907 <= 90.+1e-10


def prepare(day, dates, history):
    valid_date(day)
    require(len(dates) == 20 and dates == sorted(set(dates)) and dates[-1] < day, "须有连续20日历史")
    for value in dates:
        valid_date(value)
    symbols = sorted(set(history)-{ETF})
    require(ETF in history and len(symbols) == 105
            and sha256(" ".join(symbols).encode()).hexdigest() == POOL, "原105股和510300历史不全")
    ranks = {"dip": {}, "jump": {}}
    for code in symbols+[ETF]:
        bars = history[code]
        require(len(bars) == 20 and all(len(row) == 3 for row in bars), code+" 缺历史")
        changes = [number(row[0], True)/number(row[1], True) for row in bars]
        require(all(abs(x-1) < .12 for x in changes), code+" 历史参考价异常")
        median = statistics.median(number(row[2]) for row in bars)
        if code == ETF:
            anchor = changes
        elif median >= 1e8:
            ranks["dip"][code] = statistics.stdev(map(math.log, changes))
            ranks["jump"][code] = math.prod(changes[:10])
    order = {k: sorted(v, key=lambda code: (-v[code], code)) for k, v in ranks.items()}
    return dict(symbols=symbols, order=order, long=math.prod(anchor[-9:]), short=math.prod(anchor[-2:]))


def qualify(q):
    price = number(q["close"], True)
    ratio = price/number(q["ref"], True)
    volume = number(q["volume"])
    amount = number(q["amount"])
    require(bool(volume) == bool(amount) and type(q["outside"]) is bool, "量额或标记异常")
    require(abs(ratio-1) < .12, "十点参考价异常")
    if volume:
        low = number(q["low"], True)
        high = number(q["high"], True)
        require(low <= price <= high, "分钟价格矛盾")
        require(q["outside"] == (not low-.011 <= amount/volume <= high+.011), "量额标记矛盾")
    return bool(volume and 3 < price < 90 and abs(ratio-1) < .093)


def direction(plan, quote):
    qualify(quote)
    require(quote["volume"] > 0, "510300无量")
    ratio = quote["close"]/quote["ref"]
    if plan["long"]*ratio-1 < -.04:
        return "dip"
    if plan["short"]*ratio-1 > .025:
        return "jump"
    return "cash"


def prefix(order, observed, references):
    # Unobserved instruments carry no default qualification. Only their reference may rule them out.
    five = []
    gaps = []
    excluded = []
    depth = 0
    for depth, code in enumerate(order, 1):
        if code not in observed:
            if code in references and not possible(references[code]):
                excluded.append(code)
            else:
                gaps.append(code)
        elif observed[code]:
            five.append(code)
            if len(five) == 5:
                break
    return dict(unresolved=gaps, ruled_out=excluded, depth=depth, enough=len(five) == 5,
                unique_order=five if len(five) == 5 and not gaps else [])


def inspect(s):
    plan = prepare(s["day"], s["dates"], s["prior"])
    begin = dt.datetime.fromisoformat(s["decision_start"])
    end = dt.datetime.fromisoformat(s["captured"])
    require(begin.tzinfo is end.tzinfo is None and begin <= end
            and s["day"]+"1002" <= begin.strftime("%Y%m%d%H%M")
            and end.strftime("%Y%m%d%H%M") < s["day"]+"1005", "十点资料越窗")
    sample = s["snapshot"]
    refs = s.get("verified_refs", {})
    require(isinstance(sample, dict) and ETF in sample and set(sample) <= set(s["prior"]), "股票池有误或缺510300")
    missing = set(plan["symbols"])-set(sample)
    require(isinstance(refs, dict) and set(refs) <= missing, "另核参考价只能用于缺失的股票")
    for ref in refs.values():
        number(ref, True)
    known = {c: qualify(q) for c, q in sample.items() if c != ETF}
    prior_flags = s.get("known_outside", [])
    require(isinstance(prior_flags, list) and set(prior_flags) <= set(s["prior"]), "原始异常代码无效")
    outside = sorted(set(prior_flags) | {c for c, q in sample.items() if q["outside"]})
    trigger = direction(plan, sample[ETF])
    opened = s.get("opening")
    if opened is not None:
        require(isinstance(opened, dict) and set(opened) <= set(plan["symbols"]), "开盘持股范围异常")
    result = dict(day=s["day"], scope="假设可以重评，仅复核排序", missing=sorted(missing),
                  missing_held=sorted(missing & set(opened)) if opened is not None else None,
                  outside=outside, trigger_if_reviewable=trigger if not outside else None,
                  full_observation=False, orders_allowed=False, unique_order=[])
    if outside:
        result.update(status="量额异常，先核实已见分时")
    elif trigger == "cash":
        result.update(status="基准基金无新方向，仍需完整核验")
    else:
        result.update(prefix(plan["order"][trigger], known, refs))
        if not result["enough"]:
            result.update(status="已见合格股不足五只")
        elif result["unresolved"]:
            result.update(status="缺件可能改变前五，请先核对 unresolved 中的股票")
        else:
            result.update(status="按已提供资料排序唯一，持有期、实际可交易性和来源完整性须另核")
    return result


def main():
    p = argparse.ArgumentParser(description="仅复核排序，不接入交易账户。输入格式见V292.md。")
    p.add_argument("file", type=Path)
    args = p.parse_args()
    try:
        raw = args.file.read_bytes()
        obj = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        result = inspect(obj)
        result["sha256"] = sha256(raw).hexdigest()
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    except (KeyError, ValueError, OverflowError, TypeError, AttributeError, OSError, IndexError) as exc:
        print("资料待核 "+str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
