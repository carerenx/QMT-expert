# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_priority285.py. Synthetic only."""
from unittest import TestCase

import pandas as pd

from check_priority285 import UntriedFirst, passes, sorted_batch
from check_repeated284 import Repeated
from test_timer280 import fixture


class Priority(TestCase):
    def setUp(self):
        self.state = dict(orders={"A": dict(code="A", side=1, filled=0),
                                  "B": dict(code="B", side=-1),
                                  "C": dict(code="C", side=1, filled=100)},
                          window_misses=[{"eligible": {"B": {}, "D": {}}}])
        self.requests = [dict(code=c, side=1) for c in "ABCD"]

    def test_stable_calls_not_fills(self):
        out = sorted_batch(self.state, self.requests)
        self.assertEqual([o["code"] for o in out], list("BDAC"))
        self.assertEqual([o["code"] for o in self.requests], list("ABCD"))
        self.assertIs(out[2], self.requests[0])

    def test_other_cases_do_not_change(self):
        self.assertEqual(sorted_batch(self.state, []), [])
        sells = [dict(code=o["code"], side=-1) for o in self.requests]
        self.assertIs(sorted_batch(self.state, sells), sells)
        self.state["window_misses"] = [{"entered": []}]
        self.assertIs(sorted_batch(self.state, self.requests), self.requests)

    def test_one_extra_lot_must_wait(self):
        data = fixture()
        code = sorted(data.codes[1:])[0]
        data.bars[20, 39, data.codes.index(code)] = [10., 10.01, 9.99, 10., 50000., 500000.]
        old = Repeated(data).step(20, None, 1)
        new = UntriedFirst(data).step(20, None, 1)
        self.assertEqual(old["first"], new["first"])
        self.assertEqual(old["pos"], new["pos"])
        self.assertEqual(new["orders"][-1].code, code)
        self.assertEqual(old["orders"][1].code, code)
        self.assertLess(max(new["retry"].values()), max(old["retry"].values()))

    def test_faster_access_cannot_hide_lost_positions(self):
        pairs = pd.DataFrame(dict(old_latest_delay=[12, 10], new_latest_delay=[10, 10], minutes_saved=[2, 0],
                                  new_attempted=[4, 4], old_attempted=[4, 4], new_lost=[0, 0], old_lost=[0, 0],
                                  new_stranded=[0, 0], old_stranded=[0, 0], new_shift=[0, 0], old_shift=[0, 0],
                                  old_error=[0, 500], new_error=[1000, 0]))
        self.assertTrue(passes(pairs))
        pairs.loc[1, "new_error"] = 200
        self.assertFalse(passes(pairs))
        pairs.loc[1, "new_error"] = 0
        pairs.loc[1, "new_attempted"] = 3
        self.assertFalse(passes(pairs))
