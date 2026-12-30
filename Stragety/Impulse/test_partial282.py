# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_partial282.py. Synthetic only."""
from unittest import TestCase

from check_partial282 import BranchCounter, restored, shortfalls
from test_timer280 import fixture


def row(day, qty, targets=("A", "B")):
    return dict(day=day, pos=qty, target=set(targets))


class TestStart(TestCase):
    def test_missing_name_and_reduced_qty_differ(self):
        original = {1: row(1, {"A": 100, "B": 200}), 2: row(2, {"A": 100, "B": 200})}
        branch = {1: row(1, {"A": 50}), 2: row(2, {"A": 100, "B": 100})}
        data = restored(original, branch)
        self.assertEqual((data["lost"], data["recovered"], data["same_qty"]), (1, 1, 0))
        self.assertEqual(data["next_same_positions"], 0)
        detail = shortfalls(original, branch, ["B"])
        self.assertEqual(detail[0]["restored_on"], 2)
        self.assertEqual(detail[1]["restored_on"], "")
        self.assertFalse(detail[1]["gap_constant"])

    def test_exit_does_not_count_as_recovery(self):
        original = {1: row(1, {"A": 100}), 2: row(2, {}, ()), 3: row(3, {"A": 100})}
        branch = {1: row(1, {}), 2: row(2, {}, ()), 3: row(3, {"A": 100})}
        result = restored(original, branch)
        self.assertEqual((result["lost"], result["still_target"], result["back_before_exit"]), (1, 0, 0))
        detail = shortfalls(original, branch, ["A"])[0]
        self.assertTrue(detail["gap_constant"])
        self.assertEqual((detail["held_days"], detail["restored_on"]), (1, ""))

    def test_each_cut_begins_from_same_account(self):
        counter = BranchCounter(fixture())
        original = counter.seed(None)
        normal = counter.step(20, None)
        self.assertEqual(len(normal["first"]), 5)
        for cut in (0, 3, 1, 4, 2):
            prior = counter.restore(original)
            delayed = counter.step(20, prior, cut)
            self.assertEqual(normal["first"][:cut], delayed["first"])
            self.assertEqual(len(delayed["missed"]), 5-cut)
            self.assertFalse(set(delayed["pos"]) & set(delayed["missed"]))
            tomorrow = counter.step(21, delayed["prior"])
            self.assertEqual(set(tomorrow["pos"]), normal["target"])
        self.assertEqual(original["cash"], 50000.)
        self.assertFalse(original["pos"])

    def test_pending_dividends_and_confirmed_shares_do_not_leak(self):
        counter = BranchCounter(fixture())
        counter.due[21] = 35.
        prior = dict(positions={"A": 300}, locks={"A": ["20260401", 200]})
        seed = counter.seed(prior)
        copy = counter.restore(seed)
        copy["locks"]["A"][1] = 0
        counter.model.CONFIRMED_SHARES["B"] = 50
        counter.due[21] = 0
        self.assertEqual(counter.restore(seed), prior)
        self.assertEqual(counter.due[21], 35.)
        self.assertFalse(counter.model.CONFIRMED_SHARES)

    def test_cannot_cut_after_all_orders(self):
        with self.assertRaisesRegex(ValueError, "cut not applied"):
            BranchCounter(fixture()).step(20, None, 5)

    def test_partial_does_not_mean_filled(self):
        data = fixture()
        data.bars[20, 41:52, :, 4:] = 0.
        counter = BranchCounter(data)
        record = counter.step(20, None, 1)
        self.assertEqual(record["first"][0].qty, 0)
        self.assertEqual(record["cancels"], 1)
        self.assertEqual(len(record["missed"]), 4)
