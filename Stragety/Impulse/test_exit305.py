# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_exit305.py
import unittest

from check_exit305 import cause, detail, measure, tail
from trace_exit305 import evaluate, trace


NAMES = ["000001", "000002", "000003", "000004", "000005"]


def row(i, mode="cash", left=0, first=False, holds=(), due=0):
    return dict(day=str(20260101+i), mode=mode, left=left, first=first,
                targets=NAMES[:] if mode != "cash" else [], positions=dict.fromkeys(holds, 100),
                initial=50000, cash=50000, opening={}, orders=[], refill=False, before=[0],
                qualified=True, due={"20260110": due} if due else {})


def jump():
    return [row(i, "jump", 2-i, i == 0, NAMES) for i in range(3)]


class ExitTests(unittest.TestCase):
    def measure(self, rows):
        return measure("reset", tail(rows, 3), {"min_cents": "100"})

    def test_roll_with_overlap(self):
        rows = jump()
        rows.append(row(3, "jump", 2, True, NAMES))
        rows.extend([row(4, "jump", 1, False, NAMES), row(5, "jump", 0, False, NAMES), row(6)])
        result = self.measure(rows)
        self.assertEqual(result["obstacle"], "next")
        self.assertEqual(result["overlap"].split(), NAMES)
        self.assertEqual(result["clear_extra"], 3)
        self.assertEqual(detail("1", "reset", 2, rows[2], set(NAMES), 3)["reason"], "holding")

    def test_due_does_not_require_open_positions(self):
        result = self.measure(jump()+[row(3, due=8), row(4, due=8), row(5), row(6)])
        self.assertEqual(result["obstacle"], "due")
        self.assertEqual(result["flat_extra"], 0)
        self.assertEqual(result["clear_extra"], 2)
        self.assertEqual(result["paths"], 6)

    def test_old_and_due(self):
        result = self.measure(jump()+[row(3, holds=NAMES[:1], due=8), row(4, due=8), row(5)])
        self.assertEqual(result["unexited"], NAMES[0])
        self.assertEqual(result["obstacle"], "old")
        self.assertEqual(result["flat_extra"], 1)
        self.assertEqual(result["clear_extra"], 2)

    def test_not_truncated_mid_cycle(self):
        rows = jump()
        rows[0]["positions"] = {}
        rows[1]["positions"].pop(NAMES[-1])
        result = self.measure(rows+[row(3, holds=NAMES)])
        self.assertEqual(result["first_complete"], rows[2]["day"])
        self.assertEqual(result["missed"], 6)
        self.assertEqual(result["flat"], "")
        self.assertEqual(result["clear"], "")

    def test_reject_early_change(self):
        rows = jump()
        rows[2]["targets"].pop()
        with self.assertRaises(AssertionError):
            self.measure(rows+[row(3)])
        self.assertEqual(cause(row(3)), "flat")

    def test_flat_alone_and_joint_failure(self):
        q = dict(low=11., high=11., close=11., ref=10., volume=20000, outside=False)
        self.assertEqual(evaluate(q, 100, 11), dict(sold=0, blocked=True, other_ok=True))
        self.assertFalse(evaluate(q, 100, 11.01)["other_ok"])
        self.assertFalse(evaluate(dict(q, volume=9900), 100, 11)["other_ok"])
        self.assertEqual(evaluate(dict(q, high=11.01), 260, 11)["sold"], 200)
        self.assertEqual(evaluate(dict(q, ref=11), 60, 11)["sold"], 60)

    def test_no_request_not_a_failed_fill(self):
        c = NAMES[0]
        s = dict(day="20260109", done=True, halt=False, missed=[], targets=[], opening={c: 100},
                 positions={c: 100}, free={c: 100}, locks={}, orders={}, due={},
                 evidence={str(k): {"quotes": {c: {"volume": 0}}} for k in range(40, 100)})
        self.assertEqual(trace(s, c)["reason"], "zero_volume")
        s["evidence"].pop("99")
        self.assertEqual(trace(s, c)["reason"], "other")
        s["free"][c] = 0
        s["locks"][c] = ["20260112", 100]
        self.assertEqual(trace(s, c)["reason"], "locked")


if __name__ == "__main__":
    unittest.main()
