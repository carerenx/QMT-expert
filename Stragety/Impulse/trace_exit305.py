# -*- coding: utf-8 -*-
# python Stragety/Impulse/trace_exit305.py。先运行check_exit305.py。逐笔核实到期仍留有旧股的模拟账，见V305.md。
# 只读当日申请实际检查的分钟。成交量上限1%，涨跌幅绝对值超4.5%且高低相同的分钟拒绝成交。
import csv
from zipfile import ZipFile

from check_exit305 import save
from replay_exit305 import OLD, OUT
from review_native302 import parse


def evaluate(q, remaining, limit):
    cap = int(q["volume"]*.01)
    qty = remaining if cap >= remaining else cap//100*100
    allowed = qty > 0 and not q["outside"] and q["low"] >= limit-1e-9
    blocked = q["low"] == q["high"] and abs(q["close"]/q["ref"]-1) > .045
    return dict(blocked=blocked, other_ok=allowed, sold=qty if allowed and not blocked else 0)


def trace(s, code):
    assert s["done"] and not s["halt"] and not s["missed"] and code not in s["targets"]
    opened = s["opening"][code]
    left = s["positions"].get(code, 0)
    lock = s["locks"].get(code, ["", 0])
    assert s["free"][code]+lock[1] == left
    orders = {k: o for k, o in s["orders"].items() if o["code"] == code}
    ticks = {int(k): r for k, r in s["evidence"].items() if code in r["quotes"]}
    decisions = [r["quotes"][code] for k, r in ticks.items() if 40 <= k <= 99]
    empty = sum(q["volume"] == 0 for q in decisions)
    checked = []
    deals = []
    for key, order in orders.items():
        assert order["side"] == -1
        remain = order["qty"]
        assert key in ticks[order["start"]]["issued"]
        labels = sorted(k-2 for k, r in ticks.items() if key in r["examined"])
        assert labels == list(range(order["start"], order["last_bar"]+1))
        for label in labels:
            step = ticks[label+2]
            quote = step["quotes"][code]
            evaluation = evaluate(quote, remain, order["limit"])
            checked.append(evaluation)
            deal = order["deals"].get(str(label))
            assert evaluation["sold"] == (deal[0] if deal else 0)
            if deal:
                assert deal[1] == quote["low"]
                remain -= deal[0]
                deals.append((step["label"][8:12], deal[0], deal[1]))
        assert remain+order["filled"] == order["qty"]
    assert sum(d[1] for d in deals) == opened-left
    flat = sum(x["blocked"] for x in checked)
    possible = sum(x["blocked"] and x["other_ok"] for x in checked)
    if not left:
        reason = "sold"
    elif lock[1] == left:
        reason = "locked"
    elif not orders and empty == len(decisions) == 60:
        reason = "zero_volume"
    elif flat == len(checked) and possible:
        reason = "flat_bar"
    else:
        reason = "other"
    return dict(day=s["day"], code=code, opened=opened, locked=lock[1], release=lock[0],
                decisions=len(decisions), zero=empty, orders=len(orders), examined=len(checked),
                flat_bars=flat, flat_only=possible, sold=opened-left, left=left, reason=reason,
                executions=" ".join(f"{t}/{n}/{p}" for t, n, p in sorted(deals)),
                due=round(sum(s["due"].values()), 6))


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    rows = []
    with (OUT/"rounds.csv").open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            if not r["unexited"]:
                continue
            source = OLD if r["kind"] == "continuous" else OUT/(r["start"]+".zip")
            with ZipFile(source) as z:
                for code in r["unexited"].split():
                    for name in sorted(z.namelist()):
                        if name[:8] < r["expected"]:
                            continue
                        s = parse(z.read(name))
                        x = trace(s, code)
                        rows.append(dict(start=r["start"], kind=r["kind"], **x))
                        if not x["left"]:
                            break
                    assert rows[-1]["day"] <= r["flat"] and not rows[-1]["left"]
    save("sells", rows)
    print("records", len(rows))


if __name__ == "__main__":
    run()
