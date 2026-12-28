# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_segments247.py"。见V247.md。
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from balance_attribution_core import by_stock, common_blocks, removal


class AttributionTests(unittest.TestCase):
    def test_waits_for_every_claim(self):
        short = pd.DataFrame(dict(cash=[20., 10., 20., 20., 20.], nav=[20.]*5, targets=[0,1,0,0,0],
                                  stranded=[0]*5, due=[0]*5, missing=[0]*5))
        longer = short.copy()
        longer.loc[2, "due"] = 1.
        longer.loc[2, "cash"] -= 1.
        self.assertEqual(common_blocks([short, longer]), {1:1, 2:1, 3:1})
        with self.assertRaises(AssertionError):
            common_blocks([short, longer.iloc[:-1]])
        with self.assertRaises(AssertionError):
            common_blocks([longer.iloc[:3]])

    def test_dividend_belongs_to_overnight_inventory(self):
        dates = pd.date_range("2024-01-15", periods=3)
        days = dates.strftime("%Y-%m-%d")
        m = SimpleNamespace(days=dates, codes=["000001", "000002"], split=np.ones((3, 2)),
                            div=np.array([[1., 0.], [.1, 0.], [.2, 0.]]))
        daily = pd.DataFrame(dict(cash=[995., 2090., 2100.], nav=[1995., 2100., 2100.],
                                  targets=[2,0,0], stranded=[0]*3, due=[0,10,0], missing=[1,0,0]), index=days)
        legs = pd.DataFrame(dict(date=days[:2], code=["000001"]*2, price=[10.,11.], qty=[100,-100], fee=[5.,5.]))
        log = pd.DataFrame(dict(picks=["000001 000002", "", ""]), index=days)
        groups = common_blocks([daily])
        rows = by_stock(m, daily, log, legs, groups, 2000.)
        self.assertEqual([e["net"] for e in rows], [100., 0.])
        self.assertEqual(rows[0]["income"], 10.)
        m.split[1, 0] = 1.3
        with self.assertRaises(AssertionError):
            by_stock(m, daily, log, legs, groups, 2000.)

    def test_subtraction_uses_both_accounts_and_both_signs(self):
        pair = pd.DataFrame(dict(fixed=[-5., 2., 1.], higher=[6., -2., -1.]))
        result = removal(pair, 60000.)
        self.assertEqual(result.breaks.tolist(), [True, False, False])
        self.assertTrue(result.still_opposite.all())
        self.assertAlmostEqual(result.scaled_change.sum(), 4.5)
        self.assertAlmostEqual(removal(pair*100, 60000.).scaled_change.sum(), 450.)

    def test_tie_is_not_a_reversal(self):
        pair = pd.DataFrame(dict(fixed=[-1., 0.], higher=[1.2, 0.]))
        self.assertEqual(removal(pair, 60000.).breaks.tolist(), [True, False])
        pair["higher"] = pair.fixed*1.2
        check = removal(pair, 60000.)
        self.assertFalse(check.breaks.any())
        self.assertAlmostEqual(check.scaled_change.sum(), 0.)
        pair.loc[0, "higher"] = np.nan
        with self.assertRaises(AssertionError):
            removal(pair, 60000.)


if __name__ == "__main__":
    unittest.main()
