# -*- coding: utf-8 -*-
# python Stragety/Impulse/gate327.py  只读历史510300重合价，见V327.md。无个股采集和交易。
# 以原一分钟十点价为基准，逐月清点半小时首根收盘误差并检查是否可继续。
from collections import Counter

import daily321 as daily
import pulse326 as p


def compare(book, start, end, label):
    rows = [r for day, r in book.items() if start <= day <= end and r["origin"]]
    assert rows
    errors = Counter(r["ten_error"] for r in rows)
    return dict(scope=label, start=start, end=end, observations=len(rows), exact=errors[0],
                max_abs_ticks=max(map(abs, errors)), too_low=sum(n for x, n in errors.items() if x < 0),
                too_high=sum(n for x, n in errors.items() if x > 0),
                close_match=sum(r["close_error"] == 0 for r in rows), matched_all=int(len(rows) == errors[0]))


def run():
    book = p.history()
    p.compare_inputs(book)
    output = []
    for label, start, end in [("hf", "2026-01-05", "2026-08-20"),
                              ("hf_later", p.FIRST, "2026-08-20"),
                              ("same_source", "2026-12-09", "2026-12-18")]:
        output.append(compare(book, start, end, label))
    for month in sorted({d[:7] for d in book if book[d]["origin"]}):
        days = [day for day in book if day.startswith(month) and book[day]["origin"]]
        output.append(compare(book, days[0], days[-1], month))
    daily.save("check", output, daily.ROOT/"v327")
    print("original minute check", output[0])
    print("pass" if output[0]["matched_all"] else "stop before stock requests")


if __name__ == "__main__":
    run()
