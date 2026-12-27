# 离线合成核验 python Stragety/Impulse/test_capital166.py。无实盘入口，见V166.md。
import unittest
import pandas as pd
from capital_core import windows
from check_capital166 import paired


class CapitalTest(unittest.TestCase):
    def test_schedule(self):
        labels = list(windows())
        self.assertEqual(len(dict(labels)),21)
        self.assertEqual(labels[0],("20210104","continuous"))
        self.assertEqual(labels[-1],("20250807","latest"))
        self.assertEqual([k for k,v in labels if v=="quarter" and k.endswith("01")],
                         ["202101","202201","202301","202401","202501"])

    def data(self):
        rows = []
        for i in range(3):
            for cash in [30000,50000,100000]:
                level = (i+1)*cash/1e6
                rows.append(dict(pool="test",start=str(i),stress=True,capital=cash,gain=level,
                                 minute_dd=level,fee_rate=level,active=1.,lost=i,first_full=4,
                                 peak=.25,invested=.3))
        return pd.DataFrame(rows).sample(frac=1,random_state=166)

    def test_pair_by_window(self):
        table = paired(self.data())
        for x in table.itertuples():
            self.assertAlmostEqual(x.gain_vs30000,(int(x.start)+1)*(x.capital-30000)/1e6)
            self.assertAlmostEqual(x.gain_vs100000,(int(x.start)+1)*(x.capital-100000)/1e6)

    def test_missing_or_duplicate(self):
        data = self.data()
        with self.assertRaises(AssertionError):
            paired(data.iloc[:-1])
        with self.assertRaises(AssertionError):
            paired(pd.concat([data,data.iloc[:1]]))


if __name__=="__main__":
    unittest.main()
