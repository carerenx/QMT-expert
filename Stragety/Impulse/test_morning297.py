# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_morning297.py。只读检查隔离测试，见V297.md。
from decimal import Decimal
import unittest
from unittest.mock import patch

import check_morning297 as audit


class Morning(unittest.TestCase):
    def test_missing_batch_never_uses_partial(self):
        for stage in ("early", "morning", "first", "second"):
            for state in ("incomplete", "invalid", "unclaimed", "failed", "late"):
                statuses = dict(early="ok", morning="ok", first="ok", second="ok")
                statuses[stage] = state
                with patch.object(audit.capture, "inputs", return_value=({}, {})), patch.object(
                        audit.capture, "replay", return_value=({}, {"status": statuses})):
                    with self.assertRaises(ValueError):
                        audit.load()

    def test_time_mismatch(self):
        data = {}
        for phase, stamp in (("first", "10:10"), ("second", "10:11")):
            data[phase] = dict(rows={str(i): dict(venue="SH", tag=stamp+":00", status="ok",
                               end="2026-12-31T"+stamp+":04.123456+08:00", day=audit.capture.DAY) for i in range(19)})
        self.assertEqual(len(audit.book_times(data)), 38)
        data["first"]["rows"]["0"]["tag"] = "10:09:59"
        with self.assertRaises(AssertionError):
            audit.book_times(data)
        data["first"]["rows"]["0"]["status"] = "prior"
        self.assertEqual(audit.book_times(data)[0]["status"], "prior")

    def test_unchanged_primary_and_changed_second(self):
        plan = {"dip": ["X"], "jump": ["X"]}
        refs = {"X": Decimal("10")}
        price = {"X": dict(volume=1, close=Decimal("10.92"))}
        record = dict(early=price, morning=(price, {}))
        self.assertFalse(audit.changes(plan, refs, record, price))
        price_b = {"X": dict(volume=1, close=Decimal("10.93"))}
        row = audit.changes(plan, refs, record, price_b)[0]
        self.assertTrue(row["early_ok"] and row["minute_ok"])
        self.assertFalse(row["five_ok"])
