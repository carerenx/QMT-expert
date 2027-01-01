# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_single306.py。核实单轮模拟的现金、逐日结清差额、极值和逐年结果。见V306.md。
import csv
from math import isclose
from statistics import mean, median

from single_exit306 import BASE, OUT, rounded, save


def table(name):
    with (OUT/(name+".csv")).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def stats(group, side, window, rows):
    gains = sorted(float(r["pct"]) for r in rows)
    worst = min(rows, key=lambda r: float(r["pct"]))
    best = max(rows, key=lambda r: float(r["pct"]))
    dd = min(rows, key=lambda r: float(r["close_dd"]))
    positives = sum(float(r["profit"]) > 0 for r in rows)
    per = lambda key: mean(float(r[key]) for r in rows)
    return rounded(dict(group=group, side=side, window=window, n=len(rows), wins=positives,
                        losses=sum(x < 0 for x in gains), pct_win=100*positives/len(rows),
                        pct_mean=mean(gains), pct_median=median(gains),
                        without_top1=mean(gains[:-1]) if len(gains) > 1 else "",
                        without_top3=mean(gains[:-3]) if len(gains) > 3 else "",
                        worst=worst["start"], pct_min=gains[0], best=best["start"], pct_max=gains[-1],
                        drawdown_start=dd["start"], pct_drawdown=float(dd["close_dd"]),
                        avg_fees=per("fees"), avg_exit_fees=per("exit_fees"), avg_change=per("change"),
                        avg_net=per("profit"), avg_days=per("total_days"),
                        up_to_down=sum(float(r["at_expiry"]) > BASE > float(r["cash"]) for r in rows),
                        down_to_up=sum(float(r["at_expiry"]) < BASE < float(r["cash"]) for r in rows),
                        flat_now=sum(r["flat_extra"] == "0" for r in rows),
                        settled_now=sum(r["clear_extra"] == "0" for r in rows)))


def verify(r, timeline, sales):
    path = [d for d in timeline if d["start"] == r["start"]]
    assert len(path) == int(r["total_days"])
    assert [d["day"] for d in path] == sorted(set(d["day"] for d in path))
    assert path[-1]["day"] == r["settled"] and path[-1]["cash"] == r["cash"]
    nav = BASE
    for d in path:
        balance = float(d["beginning"])+float(d["sell"])-float(d["buy"])-float(d["fees"])
        assert isclose(balance, float(d["cash"]), abs_tol=1e-6)
        assert isclose(balance+float(d["value"])+float(d["due"]), float(d["nav"]), abs_tol=1e-6)
        nav += float(d["sell"])-float(d["buy"])-float(d["fees"])+float(d["dividend"])
        assert isclose(nav+float(d["value"]), float(d["nav"]), abs_tol=1e-6)
        if d["phase"] == "exit":
            orders = [o for o in sales if o["start"] == d["start"] and o["day"] == d["day"]]
            assert len(orders) == int(d["orders"])
            assert not float(d["buy"])
            assert isclose(sum(float(o["gross"]) for o in orders), float(d["sell"]), abs_tol=1e-6)
            assert isclose(sum(float(o["fees"]) for o in orders), float(d["fees"]), abs_tol=1e-6)
    assert isclose(nav-BASE, float(r["profit"]), abs_tol=1e-6)
    assert isclose((nav/BASE-1)*100, float(r["pct"]), abs_tol=1e-7)


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    rows = table("rounds")
    timeline = table("timeline")
    sales = table("sells")
    assert len(set(x["start"] for x in rows)) == len(rows) == 47
    for r in rows:
        verify(r, timeline, sales)
    output = []
    for group in ("qualified", "all"):
        sample = [r for r in rows if group == "all" or r["qualified"] == "1"]
        for side in ("both", "dip", "jump"):
            selected = [r for r in sample if side == "both" or r["mode"] == side]
            output.append(stats(group, side, "total", selected))
            for year in sorted(set(r["start"][:4] for r in selected)):
                part = [r for r in selected if r["start"][:4] == year]
                other = [r for r in selected if r["start"][:4] != year]
                output.append(stats(group, side, year, part))
                output.append(stats(group, side, "omit_"+year, other))
    save("summary", output)
    print("rows", len(output), "all paths reconciled")


if __name__ == "__main__":
    run()
