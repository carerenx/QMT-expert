# -*- coding: utf-8 -*-
"""python Stragety/Impulse/check_watch254.py. Read-only historical 09:35 review. See V254.md."""
from pathlib import Path

import pandas as pd

from check_qmt253 import strategy
from execution_review_core import folder, get
from main_data import ROOT
from selection_core import assemble_pool, market_cache


OUT = ROOT / "v254"


def example_result(q, m, i, plan, prior, expected):
    def quote(t, j):
        values = m.bars[i, t, j]
        bar = dict(zip(("open", "high", "low", "close", "volume", "amount"), values.tolist()))
        return q.quote_from(bar, m.reference[i, j])

    quotes = {c: quote(30, j) for j, c in enumerate(m.codes)}
    state = q.new_day(None, plan["day"], plan["dates"], prior, quotes, {})
    assert state["targets"] == expected
    next_quotes = {c: quote(39, m.codes.index(c)) for c in expected}
    orders = q.propose(state, 41, next_quotes, 50000., {})
    state.update(snapshot=quotes, capital=50000., preview=dict(orders=orders))
    return q.result_page(state, plan, history_only=True)


def review(q, m, log):
    history = {c: list(zip(m.close[:, j].tolist(), m.reference[:, j].tolist(), m.amount.iloc[:, j].tolist()))
               for j, c in enumerate(m.codes)}
    dates = m.days.strftime("%Y%m%d").tolist()
    idx = {c: j for j, c in enumerate(q.CODES)}
    start = m.days.get_loc(log.iloc[0].day)
    old = None
    rows = []
    example = None
    for i, row in enumerate(log.itertuples(), start):
        day = dates[i]
        assert day == row.day.replace("-", "")
        prior = {c: history[c][i-20:i] for c in q.CODES}
        plan = q.watch_plan(day, dates[i-20:i], prior, m.reference[i, 0], old)
        assert set(plan["dip"]) == set(plan["jump"]) == set(q.STOCKS) - set(plan["excluded"])
        assert len(plan["jump"]) + len(plan["excluded"]) == 105
        expected = row.picks.split()
        mode = "cash"
        depth = 0
        hits = 0
        if plan["carry"]:
            mode = "carry"
            assert plan["carry"] == expected and row.left == old["left"] - 1
        else:
            # The first read of the day's intraday price occurs AFTER freezing both ordered lists.
            etf = m.bars[i, 30, 0, 3]
            if etf < plan["below"]:
                mode = "dip"
            elif etf > plan["above"]:
                mode = "jump"
            assert mode == row.mode, (day, mode, row.mode)
            picks = []
            if mode != "cash":
                for rank, c in enumerate(plan[mode], 1):
                    j = idx[c]
                    price = m.bars[i, 30, j, 3]
                    volume = m.bars[i, 30, j, 4]
                    if volume > 0 and 3 < price < 90 and abs(price / m.reference[i, j] - 1) < .093:
                        picks.append(c)
                        hits += int(rank <= 10)
                        if len(picks) == 5:
                            depth = rank
                            break
                if example is None or depth > example[0]:
                    example = (depth, plan, example_result(q, m, i, plan, prior, expected))
            assert picks == expected, (day, picks, expected)
        old = dict(day=day, left=row.left, targets=expected)
        rows.append(dict(day=row.day, mode=mode, depth=depth, hits=hits,
                         outside=5-hits if depth else 0, eligible=len(plan["dip"])))
    frame = pd.DataFrame(rows)
    assert len(frame) == 1105 and frame.depth.gt(0).sum() == 47
    page = OUT / ("example_" + example[1]["day"] + ".html")
    page.write_text(q.watch_page(example[1], history_only=True), encoding="utf-8")
    page.with_name(page.stem + "_result.html").write_text(example[2], encoding="utf-8")
    print("historical example", page)
    return frame


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(parents=True, exist_ok=True)
    q = strategy()
    original = pd.read_csv(Path(__file__).with_name("original105.csv"), dtype=str)
    assert q.ORIGINAL_NAMES == dict(zip(original.code, original.name))
    verified = market_cache(q.STOCKS, OUT)
    assert len(verified[0]) == 106 and len(verified[1]) == 1437
    m = assemble_pool("original", q.STOCKS, verified[0], verified[1])
    log = get(folder("original", "strict", 2, 10), "minutes")
    assert log.day.iloc[0] == "2022-01-04" and log.day.iloc[-1] == "2026-07-28"
    frame = review(q, m, log)
    frame.to_csv(OUT/"sessions.csv", index=False)
    summary = frame.groupby("mode").agg(days=("day", "size"), min_eligible=("eligible", "min"),
                                        max_depth=("depth", "max"), hits=("hits", "sum"),
                                        outside=("outside", "sum"), missed_days=("outside", lambda n: n.gt(0).sum()))
    summary.to_csv(OUT/"watch.csv")
    print(summary.to_string())
    print(frame[frame.depth > 10].to_string(index=False))
    print(frame[frame.depth > 0].depth.value_counts().sort_index())


if __name__ == "__main__":
    main()
