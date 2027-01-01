# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_late329.py
import unittest
from types import SimpleNamespace

import numpy as np
import pandas as pd

from late329 import match
from late329 import reference_cash
from round329 import checked_grid
from starts329 import clock_cases


def row(day, mode, seed):
    return dict(day=day, mode=mode, seed=seed, names="a b c d e")


class NewWindow(unittest.TestCase):
    def test_reference_is_separate(self):
        self.assertEqual(reference_cash("002601", "2026-11-27", .30), .2917475)
        self.assertEqual(reference_cash("000333", "2026-11-30", .50), .4847312)
        self.assertEqual(reference_cash("002601", "2026-11-26", .30), .30)
        with self.assertRaises(AssertionError):
            reference_cash("002601", "2026-11-27", .50)

    def test_clock_uncertainty(self):
        signals = [row("d1", "jump", "0 5"), row("d2", "jump", "0 2 4"), row("d3", "cash", "0")]
        starts = list(clock_cases(signals))
        self.assertEqual(starts[0]["skipped"], "d1 d2")
        self.assertEqual(starts[1]["status"], "blocked_by_clock")
        self.assertEqual(starts[2]["status"], "no_trigger")
        self.assertFalse(any(s["first"] for s in starts))

    def test_expiry_and_pending(self):
        signals = [row("d1", "jump", "0"), row("d2", "cash", "0"),
                   row("d3", "cash", "0"), row("d4", "dip", "0")]
        starts = list(clock_cases(signals))
        self.assertEqual(starts[0]["expiry"], "d4")
        self.assertEqual(starts[0]["first"], "d1")
        self.assertEqual(starts[-1]["status"], "pending")

    def test_daily_reconciliation(self):
        model = SimpleNamespace(ohlc=np.ones((1, 1, 4)), trade=np.ones((1, 1), dtype=bool),
                                volume=np.full((1, 1), 241), amount=pd.DataFrame([[241]]))
        bars = np.ones((241, 6))
        self.assertEqual(match(model, 0, 0, bars), (0., 0., 0))
        with self.assertRaises(AssertionError):
            match(model, 0, 0, bars[:-1])
        bars[20, 1] = 2
        with self.assertRaises(AssertionError):
            match(model, 0, 0, bars)
        bars[20, 1] = 1
        bars[20, 4] = 100
        with self.assertRaises(AssertionError):
            match(model, 0, 0, bars)

    def test_grid_respects_fill_minute_and_cost(self):
        state = dict(initial=500, cash=395, opening={}, due={},
                     orders={"x": dict(code="a", side=1, deals={"41": [100, 1., 5.]})})
        grid = np.full(241, 500.)
        grid[41:] = 495.
        bars = np.ones((241, 1, 6))
        checked_grid(state, bars, {"a": 0}, grid)
        grid[40] = 495.
        with self.assertRaises(AssertionError):
            checked_grid(state, bars, {"a": 0}, grid)
