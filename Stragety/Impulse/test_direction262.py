"""python -m unittest discover -s Stragety/Impulse -p test_direction262.py"""
import unittest

import pandas as pd

from check_direction262 import direction, exact_direction, outcome, stats


class TestDirection(unittest.TestCase):
    def test_strict_and_priority(self):
        prior = [(1., 1., 1000.)] * 20
        for price, mode in [(0.96, "cash"), (1.025, "cash"), (0.959, "dip"), (1.026, "jump")]:
            self.assertEqual(exact_direction(prior, price, 1.), mode)
            self.assertEqual(direction(dict(below=.96, above=1.025), price), mode)
        self.assertEqual(direction(dict(below=1.04, above=1.02), 1.03), "dip")
        with self.assertRaises(ValueError):
            exact_direction(prior[:-1], 1., 1.)

    def test_no_credit_for_correct_non_trigger(self):
        self.assertEqual(outcome("cash", "cash", [], []), "quiet")
        self.assertEqual(outcome("cash", "dip", [], list("abcde")), "miss")
        self.assertEqual(outcome("dip", "cash", list("abcde"), []), "false")

    def test_wrong_side_or_order(self):
        five = list("abcde")
        self.assertEqual(outcome("dip", "jump", five, five), "opposite")
        self.assertEqual(outcome("dip", "dip", five, five[::-1]), "names")
        self.assertEqual(outcome("dip", "dip", five, five), "exact")
        with self.assertRaises(ValueError):
            outcome("dip", "dip", five, list("aaaaa"))

    def test_account_for_wrong_direction_on_both_sides(self):
        rows = []
        for predicted, actual in [("cash", "cash"), ("dip", "jump"), ("cash", "dip"),
                                  ("jump", "cash"), ("jump", "jump")]:
            first = [] if predicted == "cash" else list("abcde")
            final = [] if actual == "cash" else list("abcde")
            rows.append(dict(forecast=predicted, actual=actual, method="minute_early",
                             targets="".join(final), given_early="abcde", given_prev="abcde",
                             result=outcome(predicted, actual, first, final)))
        frame = pd.DataFrame(rows)
        data = stats(frame, "main", "any")
        self.assertEqual([data[k] for k in ("dates", "alerts", "triggers", "false", "missed", "exact")],
                         [5, 3, 3, 1, 1, 1])
        self.assertEqual(stats(frame, "main", "dip")["wrong_alert"], 1)
        self.assertEqual(stats(frame, "main", "jump")["wrong_trigger"], 1)
