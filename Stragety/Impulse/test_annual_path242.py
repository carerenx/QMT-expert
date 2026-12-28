# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_annual_path242.py"。见V242.md。
from types import SimpleNamespace
import unittest

from annual_path_core import checkpoint


class SwitchTest(unittest.TestCase):
    def test_no_implicit_liquidation_or_open_order(self):
        balance = dict(day="2022-12-30", targets=0, stranded=0, missing=0, due=0., nav=58758.31, cash=58758.31)
        ticks = dict(day="2022-12-30", mode="cash", picks="", left=0)
        checkpoint(SimpleNamespace(**balance), ticks, False)
        for field, value in (("due", 5.), ("cash", 50000.), ("stranded", 1), ("targets", 5), ("missing", 1)):
            with self.assertRaises(AssertionError):
                checkpoint(SimpleNamespace(**{**balance, field: value}), ticks, False)
        with self.assertRaises(AssertionError):
            checkpoint(SimpleNamespace(**balance), ticks, True)
        for field, value in (("day", "2023-01-03"), ("mode", "jump"), ("picks", "002466"), ("left", 1)):
            with self.assertRaises(AssertionError):
                checkpoint(SimpleNamespace(**balance), {**ticks, field: value}, False)
