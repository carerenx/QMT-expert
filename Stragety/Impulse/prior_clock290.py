# -*- coding: utf-8 -*-
# python -X utf8 Stragety/Impulse/prior_clock290.py prices.csv [V288目录]。见V290.md。
# 只读。启动前11日510300高低价或十点价约束可能的持有期。保留未触发路径。
# 新账开始后核对完整十点信号。没有资金、委托和行情接口。
import argparse
import csv
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import sys

from paper_clock289 import ETF, advance, check, common, finite, inspect, unique


def read_prices(raw):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    columns = next(reader, [])
    check(columns in (["day", "code", "low", "high"], ["day", "code", "ten"]), "价格表列名不符")
    prices = []
    for row in reader:
        check(len(row) == len(columns) and row[1] == ETF, "价格表标的或列数错误")
        values = [finite(float(v), True) for v in row[2:]]
        check(values[0] <= values[-1], "高低价颠倒")
        prices.append((row[0], values[0], values[-1]))
    check(len(prices) == 11, "必须覆盖启动前11个交易日")
    return ("ten" if columns[-1] == "ten" else "daily"), prices


def starting_states(dates, history, source, prices):
    check(len(dates) == len(history) == 20 and len(prices) == 11 and source in ("daily", "ten"), "历史长度或来源错误")
    check([p[0] for p in prices] == dates[-11:], "价格日期与原模拟的前11个交易日不一致")
    ratios = [finite(row[0], True)/finite(row[1], True) for row in history]
    possible = {0}
    for j, record in enumerate(prices, 9):
        low = finite(record[1], True)
        high = finite(record[2], True)
        close = history[j][0]
        ref = history[j][1]
        if source == "daily":
            check(low <= close <= high, "日收盘不在区间内 "+record[0])
        else:
            check(low == high, "十点必须是单值")
        check(.88 < low/ref <= high/ref < 1.12, "510300相对参考价异常 "+record[0])
        long_base = math.prod(ratios[j-9:j])
        short_base = math.prod(ratios[j-2:j])
        # Include numerical ties on both sides. A jump cannot outrank a definite dip.
        drop = long_base*(low/ref)-1 <= -.04+1e-12
        rise = short_base*(high/ref)-1 >= .025-1e-12 and long_base*(high/ref)-1 >= -.04-1e-12
        elapsed = 19-j
        if drop:
            possible.add(11-elapsed)
        if rise and elapsed < 2:
            possible.add(2-elapsed)
    return frozenset(possible)


def progress(rows, initial):
    before = initial
    for row in rows:
        potential = row["potential"]
        qualified = common(before, potential)
        check(not qualified or row["fresh"], "原模拟与已知计时冲突")
        check(not row["certain"] or qualified, "未保留原共同信号")
        after = advance(before, potential)
        yield dict(day=row["day"], potential=potential, fresh=row["fresh"], common_if_verified=qualified,
                   without_history=row["certain"], before=sorted(before), after=sorted(after),
                   targets=row["targets"], opening=row["opening"], digest=row["digest"])
        before = after


def review(path, folder):
    raw = path.read_bytes()
    supplied = read_prices(raw)
    source = supplied[0]
    prices = supplied[1]
    paths = sorted(folder.glob("*.json"))
    check(paths, "没有模拟日期记录")
    first_raw = paths[0].read_bytes()
    def records():
        yield paths[0].name, first_raw
        for other in paths[1:]:
            yield other.name, other.read_bytes()
    rows = list(inspect(records()))
    first = json.loads(first_raw.decode("utf-8-sig"), object_pairs_hook=unique)
    initial = starting_states(first["dates"], first["prior"][ETF], source, prices)
    output = list(progress(rows, initial))
    return dict(start=first["day"], supplied=source, prices_sha256=sha256(raw).hexdigest(),
                initial=sorted(initial), days=len(rows), latest=output[-1],
                first_if_verified=next((r["day"] for r in output if r["common_if_verified"]), None),
                first_without_history=next((r["day"] for r in output if r["without_history"]), None),
                warning="仅在历史价格、参考价、日期与十点标签已独立核实的前提下成立。文件不能证明当时已取得行情或账本首尾完整。仅核对新轮日历。")


def main():
    parser = argparse.ArgumentParser(description="用启动前已有的510300价格约束可能持有期")
    parser.add_argument("prices", type=Path)
    parser.add_argument("folder", nargs="?", type=Path, default=Path.home()/"Impulse288"/"PAPER")
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.prices, args.folder), ensure_ascii=False, allow_nan=False, indent=2))
    except (ValueError, csv.Error, OSError) as exc:
        print("无法确认 "+str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
