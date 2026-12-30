# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_retry283.py. Offline."""
from unittest import TestCase
from unittest.mock import Mock

from check_partial282 import BranchCounter
from check_retry283 import Resume, apply_skip, residual
from test_timer280 import fixture


class TestRepricing(TestCase):
    def test_zero_calls_no_reopening(self):
        data = fixture()
        before = BranchCounter(data).step(20, None, 0)
        after = Resume(data).step(20, None, 0)
        self.assertEqual(before, {k: after[k] for k in before})
        self.assertFalse(after["retry"])

    def test_cuts_keep_prior_and_recover(self):
        data = fixture()
        normal = BranchCounter(data).step(20, None)
        for cut in range(1, 5):
            result = Resume(data).step(20, None, cut)
            self.assertEqual(result["first"], normal["first"][:cut])
            self.assertEqual(result["retry"], dict.fromkeys(result["missed"], 43))
            self.assertEqual(result["pos"], normal["pos"])
            self.assertEqual(len(result["orders"]), 5)

    def test_new_quote_and_capacity(self):
        data = fixture()
        code = sorted(data.codes[1:])[1]
        data.bars[20, 41, data.codes.index(code)] = [10.2, 10.21, 10.19, 10.2, 40000., 408000.]
        result = Resume(data).step(20, None, 1)
        order = result["orders"][1]
        self.assertEqual((order.code, order.minute, order.limit, order.submit), (code, 43, 10.30, 400))
        self.assertEqual(result["pos"][code], 900)

    def test_late_sibling_blocks_entire_batch(self):
        data = fixture()
        code = sorted(data.codes[1:])[1]
        data.bars[20, 41, data.codes.index(code), 4:] = 0.
        result = Resume(data).step(20, None, 2)
        self.assertEqual(set(result["retry"].values()), {44})
        first = result["orders"][0].code
        audit = residual(data, 20, first, result["allocation"][first], result, "synthetic")
        self.assertEqual((audit["last_details"], audit["minute"], audit["qty"]), (code, 44, 0))

    def test_cancel_and_delay_for_new_data(self):
        data = fixture()
        data.bars[20, 41:52, :, 4:] = 0.
        result = Resume(data).step(20, None, 1)
        self.assertEqual(result["first"][0].qty, 0)
        self.assertEqual((result["cancels"], result["ready"]), (1, 52))
        self.assertEqual(set(result["retry"].values()), {54})

    def test_never_extend_the_window(self):
        data = fixture()
        data.bars[20, 41:62, :, 4:] = 0.
        result = Resume(data).step(20, None, 1)
        self.assertEqual(len(result["orders"]), 1)
        self.assertFalse(result["retry"])

    def test_halt_sell_and_followup_delegate(self):
        q = Mock()
        q.start_buy.return_value = 41
        previous = Mock()
        for halted, minute, side in [(True, 41, 1), (False, 41, -1), (False, 43, 1)]:
            apply_skip(q, previous, dict(halt=halted), minute, None, "tick", [dict(side=side)], ["x"])
        self.assertEqual(previous.call_count, 3)
        q.save.assert_not_called()

    def test_ambiguous_intent_rejected(self):
        q = Mock()
        q.start_buy.return_value = 41
        state = dict(halt=False, budget={"X": 10000.}, orders={"called": {}, "maybe": {}}, exhausted=[])
        with self.assertRaisesRegex(ValueError, "unknown unsent"):
            apply_skip(q, Mock(), state, 41, None, "tick", [dict(side=1, code="X", key="maybe")], ["called"])
        q.save.assert_not_called()
