# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_omit341.py
# V341.md。组合、前缀核验和端点选择。
from unittest import TestCase

from omit341 import common_after, summary, variants


class Omissions(TestCase):
    def test_pairs(self):
        dates = ["202101%02d" % i for i in range(1, 11)]
        groups = list(variants(dates))
        self.assertEqual(len(set(groups)), 55)
        self.assertEqual(sum(dates[0] in g for g in groups), 10)
        self.assertTrue(all(g[0] < g[1] for g in groups if len(g) == 2))

    def test_wrong_calendar(self):
        for data in (["20210101"]*2, ["20220103"], ["20210301", "20210201"]):
            with self.assertRaises(ValueError):
                list(variants(data))

    def test_joint_clear(self):
        base = [dict(event="", clear=True), dict(event="jump", clear=False),
                dict(event="", clear=False), dict(event="", clear=True)]
        changed = [base[0], dict(event="skip", clear=False), base[0], base[0]]
        self.assertEqual(common_after(base, changed, 1), 3)
        changed[0] = base[2]
        with self.assertRaises(AssertionError):
            common_after(base, changed, 1)

    def test_ends(self):
        rows = [dict(arm="both", year=120, full=115, cash=100, scenario="base"),
                dict(arm="restore", year=90, full=105), dict(arm="roll", year=90, full=110)]
        rows.extend(dict(arm="omit", year=91, full=106, size=1, omitted=str(i)) for i in range(10))
        first = summary(rows, 1, "20211231")
        self.assertEqual(first["above_roll"], 10)
        last = summary(rows, 1, "20260728")
        self.assertEqual(last["above_roll"], 0)
        self.assertEqual(last["above_restore"], 10)
        self.assertEqual(last["b_minus_r"], -5)
