# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_close298.py。V298.md，仅读临时演练。
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_close298 as audit
import watch298


class Close(unittest.TestCase):
    def test_unaccepted_stage(self):
        for stage in audit.STAGES:
            for issue in ("late", "failed", "invalid", "unclaimed", "incomplete"):
                statuses = dict.fromkeys(audit.STAGES, "ok")
                statuses[stage] = issue
                with patch.object(audit.c, "replay", return_value=({}, {"status": statuses})):
                    with self.assertRaises(ValueError):
                        audit.windows({}, {})

    def test_five_duplicate_and_other_day(self):
        row = dict(day="2026-12-31 10:00:00", close="10.25")
        folder = Path("local")
        with patch.object(audit.c, "read", return_value=[row]):
            self.assertEqual(audit.price(folder, "X"), Decimal("10.25"))
        for rows in ([], [row, row], [dict(row, day="2026-12-30 10:00:00")], [dict(row, close="0")]):
            with patch.object(audit.c, "read", return_value=rows):
                with self.assertRaises(ValueError):
                    audit.price(folder, "X")

    def test_prior_or_plan_changed(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"example"
            path.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                watch298.frozen(path, watch298.PLAN)
            with self.assertRaises(ValueError):
                audit.prior.save_once(path, b"new")
            self.assertEqual(path.read_bytes(), b"changed")

    def test_previous_board_fails_as_new(self):
        plan = dict(day="2026-12-31", asof="2026-12-30", hold_state="unknown", orders_allowed=False)
        with self.assertRaises(AssertionError):
            watch298.transform("", plan, [])

    def test_new_claim_or_rollover(self):
        plan = dict(day="2027-01-04", asof="2026-12-31", hold_state="unknown", orders_allowed=False,
                    morning_passed=True, archive_passed=True)
        for changed in (dict(hold_state="cash"), dict(orders_allowed=True), dict(morning_passed=False),
                        dict(archive_passed=False)):
            with self.assertRaises(AssertionError):
                watch298.transform("", dict(plan, **changed), None)
