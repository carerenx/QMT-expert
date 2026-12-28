# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_supplement239.py"。见V239.md。
import unittest

import pandas as pd

from supplement_core import FOCUS, subsets
from supplement_report_core import aligned, contrast, deltas


class SupplementTest(unittest.TestCase):
    def test_no_replacement(self):
        core = [f"{c:06d}" for c in range(98)]
        extras = ["002185", "002466", "002030", "600536", "002385", "002797", "002400"]
        groups = subsets(core, extras)
        self.assertEqual(set(groups["turn7"])-set(groups["rest"]), FOCUS)
        self.assertEqual(set(groups["pair"]) & set(groups["rest"]), set(core))
        self.assertEqual(len({tuple(g) for g in groups.values() if len(g) == 103}), 21)
        with self.assertRaises(AssertionError):
            subsets(core, extras[:-1] + [extras[1]])

    def test_same_boundaries(self):
        rows = [dict(label="2021-01-06", first="2021-01-06", end="2021-01-11", events=1, stage="early",
                     flat=True, due=0, cash=5., equity=5., rule="strict", pool=p) for p in ("core98", "rest")]
        data = pd.DataFrame(rows)
        names = {"core98", "rest"}
        self.assertEqual(aligned(data, names, 1).shape, (1, 2))
        for field, bad in (("end", "2021-01-12"), ("due", 1), ("flat", False), ("cash", 4.), ("stage", "recent")):
            invalid = data.copy()
            invalid.at[0, field] = bad
            with self.assertRaises(AssertionError):
                aligned(invalid, names, 1)
        for invalid in (data.iloc[:1], pd.concat([data, data])):
            with self.assertRaises(AssertionError):
                aligned(invalid, names, 1)

    def test_displacement(self):
        frame = pd.DataFrame([dict(core98=50000, pair=49900, rest=49950, turn7=50300, combined=50050, original=50400)])
        result = deltas(frame)
        self.assertEqual(result["interaction"][0], 450)
        self.assertEqual(result["pair_after_rest"][0], 350)
        self.assertEqual(result["over_original"][0], -100)
        self.assertEqual(result["rest_after_pair"][0], 400)

    def test_spike_and_period(self):
        days = [f"202{n}-01-10" for n in range(1, 7)]
        robust = contrast(pd.Series([2., 2., 2., 1., 1., 1.], index=days))
        self.assertTrue(robust["passes"])
        self.assertEqual(robust["without_three"], 3)
        peak = contrast(pd.Series([5., 0., -1., 4., 0., -1.], index=days))
        self.assertGreater(min(peak["net"], peak["early"], peak["recent"]), 0.)
        self.assertFalse(peak["passes"])
        reversal = contrast(pd.Series([2., 2., -6., 9., 9., 9.], index=days))
        self.assertFalse(reversal["passes"])
        self.assertEqual(reversal["wins"], 5)
