"""Synthetic formation, rank coverage and lot checks. No price downloads."""
from decimal import Decimal
import unittest
import numpy as np
import pandas as pd
from Impulse_v210_formation import calculate,choose
from Impulse_v211_turnover import compare
from Impulse_v212_lots import cost
from unittest.mock import patch


class Formation(unittest.TestCase):
    def test_prior_only(self):
        dates = pd.bdate_range(end="2020-12-31",periods=20).strftime("%Y%m%d")
        price = pd.Series([20.,101.],index=["a","b"])
        daily = pd.DataFrame(2400000.,index=dates,columns=price.index)
        base = pd.DataFrame(dict(turnover=1.,index300=[True,False]),index=price.index)
        table = calculate(base,price,daily,daily)
        self.assertEqual(table.need.tolist(),[50000,10000])
        np.testing.assert_allclose(table.capacity,[.2,1.])
        changed = daily.rename(index={"20201231":"20210104"})
        with self.assertRaises(AssertionError):
            calculate(base,price,changed,changed)

    def test_ties_and_membership(self):
        q = pd.DataFrame(dict(index300=[True]*150+[False]*100,score=1.),index=range(250)).sort_index(ascending=False)
        self.assertEqual(choose(q,"score"),list(range(98))+list(range(150,157)))
        self.assertEqual(choose(q,"score",False),list(range(105)))

    def test_members_are_not_picks(self):
        keys = [str(i) for i in range(105)]
        def sample(codes):
            return pd.DataFrame([dict(day="2021-01-06",mode="dip",picks=" ".join(codes))])
        with patch("Impulse_v211_turnover.members",return_value=keys):
            test = compare(dict(original=sample(keys[:5]),combined=sample(keys[1:6])))
        self.assertEqual(test.iloc[0].actual,5)
        self.assertEqual(test.iloc[1].actual,4)
        self.assertEqual(test.iloc[1].inside,5)

    def test_reserve(self):
        need,buffer = cost(Decimal("72.02"))
        self.assertEqual(need,Decimal("7217.94704"))
        self.assertEqual(buffer,Decimal("7362.31"))
