"""V234 episode and concentration checks, no external inputs."""
from types import SimpleNamespace
import pandas as pd
import unittest
from block_reset_core import contribution,settled


class Reset(unittest.TestCase):
    def test_flat_means_no_position_or_receivable(self):
        row = SimpleNamespace(cash=50000,nav=50000,targets=0,stranded=0,due=0,missing=0)
        self.assertTrue(settled(row))
        for field in ("targets","stranded","due","missing"):
            with self.subTest(field=field):
                self.assertFalse(settled(SimpleNamespace(**{**vars(row),field:1})))
        row.nav += 10
        self.assertFalse(settled(row))

    def test_largest_advantages_and_ties(self):
        row = contribution(pd.Series([-6.,2.,1.,0.,9.,2.],index=list("abcdef")))
        self.assertEqual(row["best"],"e")
        self.assertEqual(row["worst"],"a")
        self.assertEqual(row["ties"],1)
        self.assertEqual(row["wins"],4)
        self.assertEqual(row["lose_lead"],1)
        self.assertEqual(row["without_three"],-5.)
        self.assertEqual(contribution(pd.Series([1.,2.,3.,-1.]))["lose_lead"],2)
        self.assertEqual(contribution(pd.Series([1.,2.,3.,-8.]))["lose_lead"],0)
        self.assertEqual(contribution(pd.Series([1.,2.,3.,4.]))["lose_lead"],4)
