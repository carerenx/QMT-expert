# 离线核验 python Stragety/Impulse/test_contribution172.py。无实盘入口，见V172.md。
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from contributor_core import closing,selection
from check_contribution172 import correlation


class Contributions(unittest.TestCase):
    def test_no_later_price(self):
        with TemporaryDirectory() as name:
            p = Path(name)
            dates = pd.to_datetime(["2023-12-28","2023-12-29"])
            daily = pd.DataFrame(dict(day=["2023-12-28","2023-12-29","2024-01-02"],nav=[1,2,99999]))
            daily.to_csv(p/"daily.csv",index=False)
            self.assertEqual(closing(p,dates),2)
            with self.assertRaises(AssertionError):
                closing(p,pd.DatetimeIndex(daily.day))
            with self.assertRaises(AssertionError):
                closing(p,dates[-1:])

    def test_exclude_unseen_and_break_ties(self):
        frame = pd.DataFrame(dict(code=list("lkjihgfedcba"),score=[100,5,5,5,5,5,5,4,3,2,1,0],
                                  early_count=[0]+[1]*11))
        self.assertEqual(selection(frame),{"high":list("fghij"),"low":list("abcde")})

    def test_zero_in_rank(self):
        df = pd.DataFrame(dict(score=[-2,0,0,1],later_score=[4,0,0,-10]))
        self.assertAlmostEqual(correlation(df),-1.)


if __name__=="__main__":
    unittest.main()
