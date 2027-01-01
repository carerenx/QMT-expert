# -*- coding: utf-8 -*-
# python -X utf8 Stragety/Impulse/refill_review309.py [日期目录] [--json] [--all]。V309.md。仅读V302模拟账。
# 急跌第3日算510300在0.001元显示网格上的确认界限，第4日核对调整后变化、模拟申请及成交。
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from paper_clock289 import ETF, check, finite
from review_native302 import examine, parse


def recovery(terms, closing):
    second = terms["close2"]/terms["ref2"]
    third = closing/terms["ref3"]
    return terms["close1"]/terms["anchor"]*(second*third)-1


def boundary(terms):
    for key in ("anchor", "close1", "close2", "ref2", "ref3"):
        finite(terms[key], True)
    estimate = terms["anchor"]/terms["close1"]*terms["ref2"]/terms["close2"]*terms["ref3"]
    low = math.floor(estimate*1000)
    for n in range(max(1, low-1), low+3):
        if recovery(terms, n/1000) <= 1e-12 < recovery(terms, (n+1)/1000):
            return dict(below=n/1000, above=(n+1)/1000)
    raise ValueError("无法在0.001元网格核对确认边界")


def third(s, qualified):
    first = s["prior"][ETF][-2]
    second = s["prior"][ETF][-1]
    terms = dict(anchor=s["anchor"], close1=first[0], close2=second[0],
                 ref2=second[1], ref3=s["snapshot"][ETF]["ref"])
    return dict(start=s["dates"][-2], qualified=qualified, third=s["day"], terms=terms,
                targets=s["targets"], holdings=s["positions"], cash=s["cash"], **boundary(terms))


def allocation(s, code):
    orders = [o for o in s["orders"].values() if o["side"] == 1 and o["code"] == code]
    held = s["opening"].get(code, 0)
    settled = sum(o["filled"] for o in orders)
    after = s["positions"].get(code, 0)
    check(held+settled == after, "持股数量不符 "+code)
    return dict(code=code, before=held, first=sum(o["qty"] for o in orders if o["start"] == 41),
                fills=settled, after=after, debit=round(math.fsum(o["gross"]+o["fees"] for o in orders), 6))


def fourth(report, s):
    bar = s["prior"][ETF][-1]
    check(s["dates"][-1] == report["third"] and s["targets"] == report["targets"], "跨轮或缺日")
    check(abs(report["terms"]["ref3"]-bar[1]) <= 1e-9, "第三日参考价已变，请核对原始行情")
    value = recovery(report["terms"], bar[0])
    confirmed = value > 1e-12
    check(s["confirmed"] == confirmed, "确认条件不一致")
    old = sorted(set(s["opening"])-set(s["targets"]))
    check(s["refill"] == (confirmed and not old), "追加条件不一致")
    stocks = [allocation(s, c) for c in s["targets"]]
    orders = list(s["orders"].values())
    buys = math.fsum(o["gross"] for o in orders if o["side"] > 0)
    sales = math.fsum(o["gross"] for o in orders if o["side"] < 0)
    fees = math.fsum(o["fees"] for o in orders)
    check(abs(s["initial"]+sales-buys-fees-s["cash"]) < 1e-5, "模拟现金不符")
    return dict(day=s["day"], closing=bar[0], change=round(value*100, 10), confirmed=confirmed,
                refill=s["refill"], opening=s["initial"], cash=s["cash"], old=old, stocks=stocks,
                increased=sum(x["fills"] > 0 and x["before"] > 0 for x in stocks),
                new=sum(x["fills"] > 0 and x["before"] == 0 for x in stocks),
                gross=round(buys, 6), sales=round(sales, 6), fees=round(fees, 6))


def review(folder, history=False):
    paths = sorted(folder.glob("*.json"))
    check(paths, "没有已完成的V302模拟日账")
    seen = []
    previous = None
    opened = None
    reports = []
    for path in paths:
        try:
            raw = path.read_bytes()
            seen.append(sha256(raw).digest())
            s = parse(raw)
            check(path.name == s["day"]+".json", "日期不符")
            examine(s, previous)
            if s["mode"] == "dip":
                if s["left"] == 11:
                    opened = s["clock"]["qualified"]
                if s["left"] == 9:
                    check(opened is not None, "急跌起点缺失")
                    reports.append(third(s, opened))
                if s["left"] == 8:
                    check(reports and "fourth" not in reports[-1], "缺少第三日核对")
                    reports[-1]["fourth"] = fourth(reports[-1], s)
            previous = s
        except (ArithmeticError, KeyError, AttributeError, IndexError, ValueError, TypeError) as exc:
            raise ValueError(path.name+" "+str(exc)) from exc
    check(paths == sorted(folder.glob("*.json")) and all(sha256(p.read_bytes()).digest() == h
          for p, h in zip(paths, seen)), "复核期间日账变化")
    current = previous["mode"] == "dip" and previous["left"] in (8, 9)
    if not history:
        reports = reports[-1:] if current else []
    return dict(last=previous["day"], mode=previous["mode"], left=previous["left"], checked=len(paths),
                history=history, reports=reports, note="仅核对给定模拟日账。不能证明行情真实、首尾完整或实际成交。")


def render(result):
    lines = [f"V302 模拟账只读核对　截至 {result['last']}　共 {result['checked']} 日", result["note"]]
    if not result["reports"]:
        lines.append("没有适用的急跌第3或第4日记录。可用 --all 查看已完成的历史核对。")
    for r in result["reports"]:
        terms = r["terms"]
        clock = "起始计时通过" if r["qualified"] else "起始计时未确认，仅条件演练"
        lines.append(f"\n{r['start']} 急跌　{clock}　首日十点510300为 {terms['anchor']:.3f}")
        lines.append(f"{r['third']} 第3日　模拟现金 {r['cash']:.2f} 元　目标及持股")
        lines.append("　".join(f"{c} {r['holdings'].get(c, 0)}股" for c in r["targets"]))
        lines.append(f"首日收盘 {terms['close1']:.3f}　次日收盘/参考 {terms['close2']:.3f}/"
                     f"{terms['ref2']:.3f}　第3日参考 {terms['ref3']:.3f}")
        lines.append(f"按0.001元显示，第3日收盘 ≤ {r['below']:.3f} 不确认，≥ {r['above']:.3f} 满足恢复条件。")
        if "fourth" not in r:
            lines.append("尚无第4日完整日账。以上只给条件，未确认第3日收盘和实际模拟追加。")
            continue
        d = r["fourth"]
        decision = "符合模拟追加条件" if d["refill"] else "未启用模拟追加"
        lines.append(f"{d['day']} 第4日　第3日收盘 {d['closing']:.3f}　调整后 {d['change']:+.6f}%　{decision}")
        if d["old"]:
            lines.append("非目标旧股 "+" ".join(d["old"]))
        lines.append("代码　开盘股数　首批申请　全天买到　日终股数　买入含费金额")
        for x in d["stocks"]:
            lines.append(f"{x['code']}  {x['before']:>6}  {x['first']:>8}  {x['fills']:>8}  "
                         f"{x['after']:>8}  {x['debit']:>12.2f}")
        lines.append(f"原持仓增加 {d['increased']} 只　新增持股 {d['new']} 只　开盘现金 {d['opening']:.2f} 元")
        lines.append(f"买入 {d['gross']:.2f} 元　卖出 {d['sales']:.2f} 元　费用 {d['fees']:.2f} 元　"
                     f"剩余现金 {d['cash']:.2f} 元")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V302急跌第3、4日只读核对")
    parser.add_argument("folder", type=Path, nargs="?", default=Path.home()/"Impulse302"/"PAPER")
    parser.add_argument("--all", action="store_true", help="列出历史各轮")
    parser.add_argument("--json", action="store_true", help="输出JSON")
    args = parser.parse_args()
    try:
        output = review(args.folder, args.all)
        print(json.dumps(output, ensure_ascii=False, allow_nan=False) if args.json else render(output))
    except (ValueError, OSError) as error:
        parser.error(str(error))
