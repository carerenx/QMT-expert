# 离线合成核验 python Stragety/Impulse/test_grid180.py。无实盘入口，见V180.md。
import unittest
import numpy as np
import pandas as pd
from start_grid_core import minute_prefix,cutoffs,schedules


class GridChecks(unittest.TestCase):
    def test_exclusive_end(self):
        dates = pd.bdate_range("2024-02-29","2025-03-03")
        rows = list(cutoffs(dates))
        self.assertEqual(rows[0],("2024-02-29","2025-02-27"))
        self.assertEqual(rows[1],("2024-03-01","2025-02-28"))

    def test_shared_start(self):
        dates = pd.bdate_range("2024-02-29","2025-03-01")
        possible = {"2024-03-01":dict(mode="dip"),"2024-03-05":dict(mode="jump")}
        df = schedules(dates,["2024-03-05"],possible)
        self.assertEqual(df.reset.tolist(),["2024-03-01","2024-03-01"])
        self.assertTrue(df.advance.eq(2).all())

    def test_maximum_not_after_cutoff(self):
        values = np.full(482,100.)
        values[0] = 90.
        values[100] = 150.
        values[241] = 30.
        stats = minute_prefix(values,100)
        self.assertAlmostEqual(stats[0],1/3)
        self.assertAlmostEqual(stats[1],.8)
        self.assertAlmostEqual(stats[0],minute_prefix(values[:241],100)[0])

    def test_start_in_cash(self):
        self.assertAlmostEqual(minute_prefix(np.full(241,80.),100)[0],.2)


if __name__=="__main__":
    unittest.main()
