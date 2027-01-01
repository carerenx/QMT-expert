# -*- coding: utf-8 -*-
# python -X utf8 Stragety/Impulse/review_round312.py [日期文件目录]。V312.md。
# 只读复核单轮日账，等待和到期都不买。按包内金额重算，急跌第3日及第4日附加复核。
import argparse
import datetime as dt
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics

from paper_clock289 import ETF, INITIAL, LENGTHS, POOL, advance, check, finite, verify_day
from paper_review296 import opening, parse, same, transactions
from review_native302 import seed, cent_reserves
from refill_review309 import third, fourth


CAPITAL_FEN = 5000000


def screen(s, old, cents):
    day = s["day"]
    dates = s["dates"]
    history = s["prior"]
    quotes = s["snapshot"]
    check(s["run"] == "PAPER" and s["capital"] == cents/100 and not s["missed"] and not s["halt"],
          "模拟本金、模式或完整性错误")
    check(len(dates) == 20 and dates == sorted(set(dates)) and dates[-1] < day, "20日历史不全")
    for d in dates+[day]:
        verify_day(d)
    if old:
        check(old["done"] is True and dates == old["dates"][1:]+[old["day"]], "上日未完成或交易日历缺口")
    else:
        check(not s["opening"] and s["initial"] == cents/100 and not s["actions"] and not s["due"]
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
        if long_move < -.04:
            trigger = "dip"
            scores = {c: statistics.stdev(map(math.log, ratios[c])) for c in allowed}
        else:
            trigger = "jump"
            scores = {c: math.prod(ratios[c][:10]) for c in allowed}
        names = sorted(allowed, key=lambda c: (-scores[c], c))[:5]
    return trigger, names


def examine(s, old, cents):
    check(s["done"] is True and not (old and old["settled"]), "当日未结束或结清后又写入")
    signal = screen(s, old, cents)
    trigger = signal[0]
    names = signal[1]
    clock = s["clock"]
    if old:
        prior = old["clock"]
        same(clock["origin"], prior["origin"], "首日起始资料")
        before = frozenset(prior["after"])
        plain = frozenset(prior["plain_after"])
        first = prior["first"]
    else:
        before = seed(s)
        same(clock["origin"]["initial"], sorted(before), "启动前计时")
        plain = INITIAL
        first = None
    qualified = first is None and before == {0} and trigger != "cash"
    if qualified:
        first = s["day"]
    check(not qualified or len(names) == 5, "首轮目标不足五股")
    after = advance(before, trigger)
    same(clock, dict(origin=clock["origin"], before=sorted(before), plain_before=sorted(plain),
                     after=sorted(after), plain_after=sorted(advance(plain, trigger)), potential=trigger,
                     fresh=qualified, plain=qualified and plain == {0}, conditional=qualified,
                     qualified=qualified, revision=None, first=first, reserve_unit="fen"), "计时")
    carried = bool(old and old["left"])
    phase = "hold" if qualified or carried else ("exit" if first else "wait")
    mode = old["mode"] if carried else trigger if qualified else "cash"
    left = old["left"]-1 if carried else LENGTHS[mode]
    targets = old["targets"] if carried else names if qualified else []
    check(s["phase"] == phase and s["mode"] == mode and type(s["left"]) is int
          and s["left"] == left and s["targets"] == targets, "单轮阶段、模式或目标错误")
    check(phase != "hold" or left in after, "参考日历与当前持有期冲突")
    anchor = old["anchor"] if carried else s["snapshot"][ETF]["close"]
    confirmed = old["confirmed"] if carried else False
    if mode == "dip" and left == 8:
        bars = s["prior"][ETF]
        confirmed = bars[-3][0]/anchor*math.prod(x[0]/x[1] for x in bars[-2:])-1 > 1e-12
    same(s["anchor"], anchor, "起算价")
    same(s["confirmed"], confirmed, "恢复条件")
    same(s["exposure"], .5 if mode == "dip" and not confirmed else 1., "预算比例")
    same(s["refill"], mode == "dip" and left == 8 and confirmed and
         set(s["opening"]) <= set(targets), "追加条件")
    initial = dict(cash=cents/100, positions={}, locks={}, due={})
    account = opening(s, old or initial)
    orders = transactions(s, account, cent_reserves)
    check(all(o["closed"] is not None for o in orders.values()), "当日仍有未结申请")
    check(phase != "wait" or (not orders and not s["positions"] and s["cash"] == cents/100),
          "等待期间资金或仓位发生变动")
    check(phase != "exit" or all(o["side"] == -1 for o in orders.values()), "到期后存在买单")
    cleared = phase == "exit" and not (s["positions"] or s["due"] or s["locks"])
    check(s["settled"] is cleared, "单轮结清标记错误")
    return orders


def review(folder, cents=CAPITAL_FEN):
    files = sorted(folder.glob("*.json"))
    check(files, "未找到单轮模拟日账")
    previous = None
    orders = 0
    fills = 0
    fees = 0.
    waiting = 0
    entered = None
    refill = None
    seen = []
    for path in files:
        try:
            raw = path.read_bytes()
            seen.append(sha256(raw).digest())
            s = parse(raw)
            check(path.name == s["day"]+".json", "日期文件名不符")
            journal = examine(s, previous, cents)
            orders += len(journal)
            fills += sum(len(o["deals"]) for o in journal.values())
            fees += math.fsum(o["fees"] for o in journal.values())
            if s["phase"] == "wait":
                waiting += 1
            if s["clock"]["qualified"]:
                entered = dict(day=s["day"], mode=s["mode"], targets=s["targets"])
            if s["mode"] == "dip" and s["left"] == 9:
                refill = third(s, True)
            if s["mode"] == "dip" and s["left"] == 8:
                check(refill is not None, "缺少第3日")
                refill["fourth"] = fourth(refill, s)
            previous = s
        except (ArithmeticError, KeyError, AttributeError, IndexError, ValueError, TypeError) as exc:
            raise ValueError(path.name+" "+str(exc)) from exc
    check(files == sorted(folder.glob("*.json")) and all(sha256(p.read_bytes()).digest() == h
          for p, h in zip(files, seen)), "复核时日账发生变化")
    closed = previous["settled"]
    label = "已结清，不再开仓" if closed else {"wait": "空仓等待首次确认", "hold": "首轮持有期",
            "exit": "到期只卖，待卖完或收款"}[previous["phase"]]
    return dict(status=label, capital=cents/100, start=previous["clock"]["origin"]["day"], days=len(files),
                end=previous["day"], waiting=waiting, entered=entered, remaining=previous["left"],
                settled=closed, positions=previous["positions"], locked=previous["locks"], due=previous["due"],
                cash=round(previous["cash"], 6), net=round(previous["cash"]-cents/100, 6) if closed else None,
                fees=round(fees, 6), orders=orders, fills=fills, refill=refill,
                note="仅核对所给模拟日账内部一致性。实际行情、窗口和成交须另行核实。")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V312独立首轮模拟日账只读复核")
    default = Path.home()/("Impulse312_"+str(CAPITAL_FEN)+"fen")/"PAPER"
    parser.add_argument("folder", type=Path, nargs="?", default=default)
    try:
        print(json.dumps(review(parser.parse_args().folder), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
