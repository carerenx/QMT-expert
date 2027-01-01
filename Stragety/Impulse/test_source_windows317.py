# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_source_windows317.py
import unittest

import source_windows317 as sw


def example(wait, duration, mode="dip", first="signal", end="settled"):
    return dict(first=first, wait=str(wait), days3=str(duration), mode=mode, end3=end)


EMPTY = dict(first="", wait="", days3="", mode="", end3="")


class SourceWindowTests(unittest.TestCase):
    def test_sessions(self):
        days = sw.calendar()
        self.assertEqual(len(days), 59)
        self.assertEqual(days.index(sw.MISSING), 35)
        self.assertEqual([d.isoformat() for d in days[34:37]],
                         ["2026-10-27", "2026-10-28", "2026-10-29"])

    def test_missing_session_counts_even_on_exit_or_entry(self):
        for attempt in (example(30, 36), example(35, 39)):
            result = sw.classify(attempt, EMPTY, "3", 35, 23)
            self.assertEqual(result["across"], 1)
            self.assertEqual(result["lost"], 1)
        self.assertTrue(sw.classify(example(20, 35), EMPTY, "3", 35, 23)["left"])

    def test_restart_dates(self):
        original = example(36, 59)
        restart = example(0, 23)
        self.assertTrue(sw.classify(original, restart, "3", 35, 23)["same_later"])
        result = sw.classify(original, example(3, 23, first="other"), "3", 35, 23)
        self.assertFalse(result["same_later"])
        self.assertTrue(result["either"])
        with self.assertRaises(ValueError):
            sw.classify(original, example(0, 20, end="early"), "3", 35, 23)

    def test_censoring_and_distinct_directions(self):
        for original in (EMPTY, example(50, 60)):
            self.assertTrue(sw.classify(original, EMPTY, "3", 35, 23)["unfinished"])
            self.assertTrue(sw.classify(original, example(0, 23), "3", 35, 23)["gained"])
            self.assertFalse(sw.classify(original, example(11, 24), "3", 35, 23)["either"])
        result = sw.classify(example(0, 13), example(0, 4, "jump", "second"), "3", 35, 23)
        self.assertTrue(result["opposite"])

    def test_independent_calendar_join(self):
        # 使用日期端点重算，不用等待和结清天数。
        inputs = sw.load_starts()
        dates = inputs[0]
        rows = inputs[1]
        for row in sw.calculate(*inputs, sw.calendar()):
            if row["year"] != "all":
                continue
            totals = {key: 0 for key in sw.FIELDS}
            end = "end" + row["wan"]
            for i in range(len(dates) - 58):
                original = rows[dates[i], row["history"]]
                second = rows[dates[i + 36], "daily"]
                cut = dates[i + 35]
                last = dates[i + 58]
                a = dates[i] <= original[end] <= last
                b = dates[i] <= original[end] < cut
                c = cut < second[end] <= last
                totals["starts"] += 1
                totals["whole"] += a
                totals["left"] += b
                totals["across"] += a and original["first"] <= cut <= original[end]
                totals["later"] += a and original["first"] > cut
                totals["unfinished"] += not a
                totals["new_right"] += c
                totals["same_later"] += a and c and original["first"] == second["first"]
                totals["either"] += b or c
                totals["lost"] += a and not (b or c)
                totals["gained"] += (b or c) and not a
                totals["both"] += b and c
                totals["opposite"] += b and c and original["mode"] != second["mode"]
            self.assertEqual(totals, {key: row[key] for key in sw.FIELDS})


if __name__ == "__main__":
    unittest.main()
