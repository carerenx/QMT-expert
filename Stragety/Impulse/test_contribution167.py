# 合成测试 python Stragety/Impulse/test_contribution167.py。离线运行，见V167.md。
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from contribution_core import contributions,contrast
from check_near167 import largest


class AttributionTest(unittest.TestCase):
    def test_dividend_split_sale(self):
        days = pd.date_range("2025-01-06",periods=3)
        market = {"600000":dict(close=[9.,10.,6.],split=[1.,1.,2.],div=[0.,0.,.2])}
        with TemporaryDirectory() as temp:
            source = Path(temp)
            (source/"daily.csv").write_text("day,nav\n2025-01-07,2095\n2025-01-08,2300\n")
            (source/"fills.csv").write_text("date,code,qty,price,fee\n2025-01-07,600000,100,9.,5.\n"
                                            "2025-01-08,600000,-100,5.9,5.\n")
            data = contributions(source,2000.,market,days)
        self.assertEqual(data.held.tolist(),[100,100])
        self.assertEqual(data.carry.iloc[-1],220.)
        self.assertAlmostEqual(data.trading.iloc[-1],-10.)
        self.assertAlmostEqual(data.contribution.sum(),.15)
        change = contrast(data,data.iloc[:1])
        self.assertAlmostEqual(change.delta.sum(),-.1025)
        self.assertEqual(change.absent.sum(),1)

    def test_worst_metrics_can_be_on_opposite_sides(self):
        a = dict(pool="A",start="202104",center=50000,label="quarter")
        low = dict(**a,capital=49500,magnitude=.01,flip=False,change_dd=.03,change_lost=0,change_first=0)
        high = dict(**a,capital=50500,magnitude=.02,flip=True,change_dd=.01,change_lost=5,change_first=1)
        result = largest(pd.DataFrame([high,low])).iloc[0]
        self.assertEqual(result.capital,50500)
        self.assertEqual(result.any_change_dd,.03)
        self.assertEqual(result.any_change_lost,5)
        self.assertTrue(result.any_flip)


if __name__=="__main__":
    unittest.main()
