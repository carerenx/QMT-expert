"""V235. Shared codes, asymmetric selection and signed accounting contributions."""
import unittest
import pandas as pd
from block_names_core import group,summarize
from check_origin235 import overlap


class Origin(unittest.TestCase):
    def test_membership_differs_from_selection(self):
        left = set("abcde")
        right = set("bcdef")
        actual = {c:group(c,left,right,set("abcd"),set("cdef")) for c in left|right}
        self.assertEqual(actual,dict(a="original_only",b="shared_original",c="both",d="both",
                                     e="shared_alternative",f="alternative_only"))
        with self.assertRaises(AssertionError):
            group("f",left,right,set("fab"),set("ed"))

    def test_one_common_order_two_different_depths(self):
        left = list("abmcndef")
        right = list("axbcdef")
        result = overlap(left,right,set("abcdef"))
        self.assertEqual(result["extra_side"],"alternative")
        self.assertEqual(result["codes"],"d")
        with self.assertRaises(AssertionError):
            overlap(left,list("axbdcef"),set("abcdef"))

    def test_signed_components(self):
        result = summarize(pd.Series(dict(original_only=9.,alternative_only=-11.,shared_original=5.,both=1.)))
        self.assertEqual(result["net"],4.)
        self.assertEqual(result["share"],-.5)
        self.assertFalse(result["majority"])
        self.assertIsNone(summarize(pd.Series(dict(both=-10.)))["share"])
