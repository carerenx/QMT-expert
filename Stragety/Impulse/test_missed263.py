"""python -m unittest discover -s Stragety/Impulse -p test_missed263.py"""
import unittest

import pandas as pd

from Impulse_v263_missed import planned


def example():
    picks = "000001 000002 000003 000004 000005"
    rows = []
    events = []
    for i in range(7):
        day = f"2026-12-{i+1:02d}"
        if i in (0, 3):
            events.append(dict(day=day, actual="jump", forecast="cash" if i == 0 else "jump", targets=picks))
        rows.append(dict(day=day, mode="cash" if i == 6 else "jump", left=2-i%3 if i < 6 else 0,
                         picks="" if i == 6 else picks))
    return pd.DataFrame(rows), pd.DataFrame(events).set_index("day")


class TestMissed(unittest.TestCase):
    def test_skip_then_immediately_resume(self):
        data = example()
        scenario = planned(data[0], data[1], {"jump"})
        self.assertEqual(scenario[1], ["2026-12-01"])
        self.assertEqual([r["event"] for r in scenario[0].values()], [None]*3 + ["2026-12-04"]*3 + [None])

    def test_unaffected_direction(self):
        data = example()
        self.assertEqual(planned(data[0], data[1], {"dip"}), planned(data[0], data[1], set()))

    def test_inconsistent_history(self):
        data = example()
        data[0].loc[1, "left"] = 0
        with self.assertRaises(ValueError):
            planned(data[0], data[1], {"jump"})

    def test_incomplete_or_unpaired(self):
        data = example()
        with self.assertRaises(ValueError):
            planned(data[0].iloc[:4], data[1], {"jump"})
        with self.assertRaises(ValueError):
            planned(data[0], data[1].iloc[:1], {"jump"})
