"""Deterministic tests of prior data and one-slot ranking."""
from types import SimpleNamespace
import numpy as np
import pandas as pd
import unittest
from Impulse_v209_capacity import score,nightly,prioritize


class Capacity(unittest.TestCase):
    def test_lots_and_boundary(self):
        prices = np.array([5.,200.,8.01])
        q = np.tile([200000,10000,120000],(20,1))
        q[:10,0] -= 1
        q[:11,2] -= 1
        data = score(prices,q,q,q)
        self.assertEqual(data["need"].tolist(),[200000,10000,120000])
        self.assertEqual(data["clock_flag"].tolist(),[False,False,True])
        with self.assertRaises(AssertionError):
            score(prices,q[:-1],q,q)

    def test_date_isolation(self):
        n = 1373
        dates = pd.bdate_range(end="2021-01-06",periods=21).append(pd.bdate_range("2021-01-07",periods=n-21))
        m = SimpleNamespace(codes=["510300","600000"],days=dates,pool="fixture",
                            bars=np.zeros((n,115,2,6)),amount=pd.DataFrame(np.ones((n,2))),
                            close=np.full((n,2),10.))
        marks = {"600000":dict(full_volume=np.full(n,24_000_000.))}
        initial,actual = nightly(m,marks)
        self.assertEqual(initial.daily.iloc[0],20)
        m.bars[20,38,1,4] = 200000
        m.bars[20,41,1,4] = 200000
        changed,new = nightly(m,marks)
        pd.testing.assert_series_equal(initial.iloc[0],changed.iloc[0])
        self.assertNotEqual(actual[0],new[0])
        self.assertNotEqual(initial.clock.iloc[1],changed.clock.iloc[1])

    def test_ties(self):
        frame = pd.DataFrame(dict(pool="A",day="2026-01-06",code=list("edcba"),clock=1,daily=3,
                                  clock_ratio=1.,daily_ratio=[1,2,2,2,2],amount=1.))
        result = prioritize(frame)
        self.assertEqual(result[result.clock_first].code.tolist(),["a"])
        self.assertEqual(result[result.daily_first].code.tolist(),["e"])
