# -*- coding: utf-8 -*-
# python -X utf8 Stragety/Impulse/paper_clock289.py [V288模拟日期文件目录]。见V289.md。
# 只读。逐日复核十点信号，枚举启动前可能剩余的0至11天。仅全体都可重评且触发才标记共同新轮。
# 不读账户，不修改原账本和策略。存在旧持股时不能据此认定账户可同步。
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
INITIAL = frozenset(range(12))
LENGTHS = {"dip": 11, "jump": 2, "cash": 0}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def advance(before, potential):
    length = LENGTHS[potential]
    return frozenset(x-1 if x else length for x in before)


def common(before, potential):
    return before == {0} and potential != "cash"


def unique(pairs):
    data = dict(pairs)
    check(len(data) == len(pairs), "JSON键重复")
    return data


def finite(x, positive=False):
    check(type(x) in (int, float) and math.isfinite(x) and (x > 0 if positive else x >= 0), "量价异常")
    return x


def verify_day(day):
    when = dt.datetime.strptime(day, "%Y%m%d")
    check(day >= "20200101" and when.weekday() < 5 and when.strftime("%Y%m%d") == day, "日期错误")


def screen(s, old):
    day = s["day"]
    dates = s["dates"]
    history = s["prior"]
    quotes = s["snapshot"]
    check(s["run"] == "PAPER" and s["capital"] == 50000 and not s["missed"] and not s["halt"],
          "需要原版完整模拟记录")
    check(len(dates) == 20 and dates == sorted(set(dates)) and dates[-1] < day, "20日历史不全")
    for d in dates+[day]:
        verify_day(d)
    if old:
        check(old["done"] is True and dates == old["dates"][1:]+[old["day"]], "上日未完成或交易日历缺口")
    else:
        check(not s["opening"] and s["initial"] == 50000 and not s["actions"] and not s["due"]
              and not s["locks"], "首日有继承记录")
    start = dt.datetime.fromisoformat(s["decision_start"])
    end = dt.datetime.fromisoformat(s["captured"])
    check(start.tzinfo is end.tzinfo is None and start <= end and day+"1002" <= start.strftime("%Y%m%d%H%M")
          and end.strftime("%Y%m%d%H%M") < day+"1005", "十点决策跨窗")
    stocks = sorted(set(history)-{ETF})
    check(len(history) == 106 and set(history) == set(quotes)
          and sha256(" ".join(stocks).encode()).hexdigest() == POOL, "缺少原105或510300")
    allowed = []
    ratios = {}
    for c in stocks+[ETF]:
        bars = history[c]
        check(len(bars) == 20 and all(len(b) == 3 for b in bars), c+" 历史缺失")
        if old:
            check(bars[:-1] == old["prior"][c][1:], c+" 历史出现修订")
        ratios[c] = [finite(b[0], True)/finite(b[1], True) for b in bars]
        median = statistics.median(finite(b[2]) for b in bars)
        q = quotes[c]
        price = finite(q["close"], True)
        volume = finite(q["volume"])
        move = price/finite(q["ref"], True)-1
        check(bool(volume) == bool(finite(q["amount"])) and type(q["outside"]) is bool, c+" 量额矛盾")
        check(abs(move) < .12 and all(abs(v-1) < .12 for v in ratios[c]), c+" 参考价异常")
        if c != ETF and median >= 1e8 and volume and 3 < price < 90 and abs(move) < .093:
            allowed.append(c)
    check(len(allowed) == s["eligible"] and quotes[ETF]["volume"] > 0, "合格数或基金成交量异常")
    today = quotes[ETF]["close"]/quotes[ETF]["ref"]
    long_move = math.prod(ratios[ETF][-9:])*today-1
    short_move = math.prod(ratios[ETF][-2:])*today-1
    check(abs(s["long_move"]-long_move) < 1e-10 and abs(s["short_move"]-short_move) < 1e-10, "方向指标错误")
    trigger = "cash"
    names = []
    if allowed and (long_move < -.04 or short_move > .025):
        check(len(allowed) >= 5, "不足五股")
        if long_move < -.04:
            trigger = "dip"
            scores = {c: statistics.stdev(map(math.log, ratios[c])) for c in allowed}
        else:
            trigger = "jump"
            scores = {c: math.prod(ratios[c][:10]) for c in allowed}
        names = sorted(allowed, key=lambda c: (-scores[c], c))[:5]
    carried = bool(old and old["left"])
    expected = old["mode"] if carried else trigger
    left = old["left"]-1 if carried else LENGTHS[trigger]
    targets = old["targets"] if carried else names
    check(s["mode"] == expected and type(s["left"]) is int and s["left"] == left
          and s["targets"] == targets, "十点决定或剩余日数不符")
    return trigger


def inspect(records):
    before = INITIAL
    old = None
    for name, raw in records:
        try:
            s = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
            check(s["day"]+".json" == name, "日期与文件名不符")
            potential = screen(s, old)
            fresh = potential != "cash" and not (old and old["left"])
            certain = common(before, potential)
            after = advance(before, potential)
            check(s["left"] in after and (not certain or fresh), "日历冲突")
            yield dict(day=s["day"], potential=potential, fresh=fresh, certain=certain,
                       before=sorted(before), after=sorted(after), opening=sorted(s["opening"]),
                       due=sum(finite(x) for x in s["due"].values()), targets=s["targets"],
                       left=s["left"], done=s["done"], digest=sha256(raw).hexdigest())
            before = after
            old = s
        except (ValueError, AttributeError, IndexError, KeyError, TypeError, OverflowError) as exc:
            raise ValueError(name+" "+str(exc)) from exc


def review(folder):
    paths = sorted(folder.glob("*.json"))
    check(paths, "没有模拟日期记录")
    rows = list(inspect((p.name, p.read_bytes()) for p in paths))
    last = rows[-1]
    qualified = [r["day"] for r in rows if r["certain"]]
    if last["certain"]:
        result = "当天是共同新信号。只确认信号日历，持仓与资金须另核。"
    elif last["fresh"]:
        result = "模拟新信号。其他初值可能仍在持有期。"
    elif last["potential"] != "cash":
        result = "当天有潜在方向，模拟仍处持有期。"
    else:
        result = "当天无潜在新信号。"
    return dict(summary=result, first_day=rows[0]["day"], days=len(rows), first_common=next(iter(qualified), None),
                common_count=len(qualified), latest=last,
                warning="仅核对所给文件的信号顺序，无法证明没有遗漏开头或尾部记录，不能证明行情真实或账户一致。")


def main():
    parser = argparse.ArgumentParser(description="只读核对V288模拟新信号的计时")
    parser.add_argument("folder", type=Path, nargs="?", default=Path.home()/"Impulse288"/"PAPER")
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.folder), ensure_ascii=False, allow_nan=False, indent=2))
    except (ValueError, OSError) as exc:
        print("无法确认 "+str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
