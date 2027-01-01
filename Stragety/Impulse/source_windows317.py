# -*- coding: utf-8 -*-
# 离线检查：python Stragety/Impulse/source_windows317.py
# 将已知的510300缺口放在等长旧窗口中，核算原首轮与拆段重启能否结清。
# 只读V313表，不接行情或账户，不作交易。口径和数据来源见V317.md。
import csv
from collections import Counter
from datetime import date
from datetime import timedelta
from pathlib import Path


HOME = Path(__file__).resolve().parent
OUT = HOME.parents[1] / "output" / "impulse" / "v317"
MISSING = date(2026, 10, 28)
FIELDS = (
    "starts", "whole", "left", "across", "later", "unfinished",
    "new_right", "same_later", "either", "lost", "gained",
    "both", "opposite",
)


def calendar():
    first = date(2026, 9, 1)
    last = date(2026, 11, 30)
    days = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        if day == date(2026, 9, 25) or date(2026, 10, 1) <= day <= date(2026, 10, 7):
            continue
        if day.weekday() < 5:
            days.append(day)
    if Counter(day.month for day in days) != {9: 21, 10: 17, 11: 21}:
        raise ValueError("交易日历与来源月度说明不一致")
    return days


def read_table(name):
    with (HOME / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def finished(row, money, length):
    field = row["days" + money]
    return bool(field) and int(field) <= length


def load_starts():
    rows = read_table("V313_starts.csv")
    dates = sorted({r["start"] for r in rows})
    keyed = {(r["start"], r["history"]): r for r in rows}
    if len(rows) != len(keyed) or len(rows) != 2 * len(dates):
        raise ValueError("起点缺失或重复")
    if len(dates) != 1105 or dates[0] != "20220104" or dates[-1] != "20260728":
        raise ValueError("历史范围变化")
    for i, day in enumerate(dates):
        for history in ("full", "daily"):
            row = keyed[day, history]
            if int(row["observed"]) != len(dates) - i:
                raise ValueError(day)
            if not row["first"]:
                if any(row[k] for k in ("mode", "wait", "days3", "days5", "end3", "end5")):
                    raise ValueError("未开轮却有计时")
                continue
            wait = int(row["wait"])
            if wait < 0 or dates[i + wait] != row["first"] or row["mode"] not in ("dip", "jump"):
                raise ValueError("开轮日不符")
            for money in ("3", "5"):
                length = int(row["days" + money])
                if length <= wait or dates[i + length - 1] != row["end" + money]:
                    raise ValueError("结清日期不符")
    for check in read_table("V313_windows.csv"):
        if check["year"] != "all":
            continue
        horizon = int(check["horizon"])
        money = {"3000000": "3", "5000000": "5"}[check["cents"]]
        group = [keyed[day, check["history"]] for day in dates[:len(dates) - horizon + 1]]
        if len(group) != int(check["starts"]) or sum(
            finished(r, money, horizon) for r in group
        ) != int(check["settled"]):
            raise ValueError("与V313窗口汇总不符")
    return dates, keyed


def classify(original, restart, money, left, right):
    whole = finished(original, money, left + 1 + right)
    early = finished(original, money, left)
    later = whole and int(original["wait"]) > left
    across = whole and not early and not later
    new_right = finished(restart, money, right)
    same = later and new_right and original["first"] == restart["first"]
    if same and (original["mode"] != restart["mode"] or
                 original["end" + money] != restart["end" + money]):
        raise ValueError("同日开轮却方向或结清日不一致")
    either = early or new_right
    both = early and new_right
    return dict(
        starts=1, whole=int(whole), left=int(early), across=int(across),
        later=int(later), unfinished=int(not whole), new_right=int(new_right),
        same_later=int(same), either=int(either), lost=int(whole and not either),
        gained=int(either and not whole), both=int(both),
        opposite=int(both and original["mode"] != restart["mode"]),
    )


def calculate(dates, keyed, days):
    left = days.index(MISSING)
    right = len(days) - left - 1
    if min(left, right) < 1:
        raise ValueError("无有效分段")
    for history in ("full", "daily"):
        for money in ("3", "5"):
            groups = {"all": Counter()}
            for i in range(len(dates) - len(days) + 1):
                start = dates[i]
                original = keyed[start, history]
                restart = keyed[dates[i + left + 1], "daily"]
                values = classify(original, restart, money, left, right)
                groups["all"].update(values)
                groups.setdefault(start[:4], Counter()).update(values)
            for year, counts in groups.items():
                if (counts["whole"] != counts["left"] + counts["across"] + counts["later"]
                        or counts["either"] != counts["whole"] - counts["lost"] + counts["gained"]
                        or counts["either"] != counts["left"] + counts["new_right"] - counts["both"]):
                    raise ValueError("分组计数不一致")
                yield dict(history=history, wan=money, year=year, left_days=left,
                           right_days=right, **{k: counts[k] for k in FIELDS})


def main():
    days = calendar()
    inputs = load_starts()
    rows = list(calculate(*inputs, days))
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "coverage.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        if row["year"] == "all":
            print(row)


if __name__ == "__main__":
    main()
