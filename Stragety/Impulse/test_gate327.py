# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_gate327.py
import unittest

from gate327 import compare


class CalibrationTests(unittest.TestCase):
    def test_one_tick_fails(self):
        sample = {"a": dict(origin="hf", ten_error=0, close_error=0),
                  "b": dict(origin="hf", ten_error=-1, close_error=0),
                  "c": dict(origin="", ten_error=None, close_error=0)}
        self.assertEqual(compare(sample, "a", "a", "test")["matched_all"], 1)
        item = compare(sample, "a", "c", "test")
        self.assertEqual(item["observations"], 2)
        self.assertEqual(item["matched_all"], 0)
        with self.assertRaises(AssertionError):
            compare(sample, "c", "c", "empty")
