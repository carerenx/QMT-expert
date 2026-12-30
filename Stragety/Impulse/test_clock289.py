# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_clock289.py。见V289.md。
import csv
import datetime as dt
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import paper_clock289 as clock


def fixture():
    with Path(__file__).with_name("original105.csv").open(encoding="utf-8-sig") as f:
        codes = sorted(r["code"] for r in csv.DictReader(f))
    days = [dt.date(2024, 2, 1)+dt.timedelta(days=n) for n in range(65)]
    dates = [d.strftime("%Y%m%d") for d in days if d.weekday() < 5][-32:]
    history = {c: [[10., 10., 2e8] for _ in range(20)] for c in codes+[clock.ETF]}
    entries = []
    for i in range(20, 32):
        day = dates[i]
        q = {c: dict(close=10., ref=10., amount=1e5, volume=1e4, outside=False) for c in history}
        jump = i == 31
        if jump:
            q[clock.ETF].update(close=10.3, amount=103000.)
        stamp = dt.datetime.strptime(day+"100203", "%Y%m%d%H%M%S").isoformat()
        entries.append(dict(run="PAPER", day=day, dates=dates[i-20:i], prior=history, snapshot=q,
                            decision_start=stamp, captured=stamp, capital=50000, initial=50000,
                            due={}, actions={}, locks={}, opening={}, missed=[], halt="", done=True,
                            eligible=105, long_move=.03 if jump else 0., short_move=.03 if jump else 0.,
                            targets=codes[:5] if jump else [], mode="jump" if jump else "cash",
                            left=2 if jump else 0))
    return entries


def run_rows(entries):
    return list(clock.inspect((e["day"]+".json", json.dumps(e).encode()) for e in entries))


class ClockTest(unittest.TestCase):
    def test_no_look_ahead(self):
        entries = fixture()
        result = run_rows(entries)
        self.assertEqual(run_rows(entries[:-1]), result[:-1])
        self.assertTrue(result[-1]["certain"])
        self.assertEqual(result[-1]["before"], [0])
        self.assertEqual(result[-1]["after"], [2])
        self.assertFalse(run_rows(entries[-11:])[-1]["certain"])

    def test_first_day(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            with self.assertRaises(ValueError):
                clock.review(path)
            entry = fixture()[-1]
            raw = json.dumps(entry).encode()
            file = path/(entry["day"]+".json")
            file.write_bytes(raw)
            report = clock.review(path)
            self.assertTrue(report["latest"]["fresh"])
            self.assertFalse(report["latest"]["certain"])
            self.assertIsNone(report["first_common"])
            self.assertEqual(file.read_bytes(), raw)
            self.assertEqual(list(path.iterdir()), [file])

    def test_signals_repeat(self):
        for mode in ("jump", "dip"):
            possible = clock.INITIAL
            for _ in range(150):
                self.assertFalse(clock.common(possible, mode))
                possible = clock.advance(possible, mode)

    def test_single_positive_is_not_ready(self):
        self.assertFalse(clock.common({2}, "jump"))
        self.assertFalse(clock.common({0, 2}, "dip"))
        self.assertFalse(clock.common({0}, "cash"))
        self.assertTrue(clock.common({0}, "dip"))
        self.assertEqual(clock.advance({0, 3}, "jump"), {2})

    def test_missing_day(self):
        entries = fixture()
        with self.assertRaisesRegex(ValueError, "日历缺口"):
            run_rows([entries[0], entries[2]])

    def test_bad_state(self):
        for patch in [dict(opening={"000001": 100}), dict(run="OBSERVE"), dict(eligible=104),
                      dict(halt="失败"), dict(missed=[[41, 41]]), dict(left=2), dict(targets=["000001"]),
                      dict(captured="2024-04-01T10:05:00"), dict(initial=49999), dict(short_move=.05)]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                run_rows([dict(fixture()[0], **patch)])

    def test_missing_symbol_and_revision(self):
        a = fixture()[0]
        b = fixture()[1]
        b["prior"]["510300"][0][0] += .01
        with self.assertRaisesRegex(ValueError, "修订"):
            run_rows([a, b])
        del a["snapshot"]["510300"]
        with self.assertRaisesRegex(ValueError, "原105"):
            run_rows([a])

    def test_duplicate_field(self):
        with self.assertRaisesRegex(ValueError, "JSON键重复"):
            list(clock.inspect([("20240102.json", b'{"day":"20240102","day":"20240102"}')]))


if __name__ == "__main__":
    unittest.main()
