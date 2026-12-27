"""V219 ranking and membership accounting."""
import unittest
import pandas as pd
from rank_union_core import combine,compare


class Blend(unittest.TestCase):
    def test_union_tie_uses_code(self):
        scores = ["d","a","b","c","e"]
        amounts = ["a","c","b","d","e"]
        ranked,selected = combine(scores,amounts,["other"],2)
        self.assertEqual(list(ranked.index),["a","d","c"])
        self.assertEqual(selected,["a","d","other"])
        _,swapped = combine(["b","a"],["a","b"],[],1)
        self.assertEqual(swapped,["a"])
        with self.assertRaises(AssertionError):
            combine(scores,amounts,["b"],2)

    def test_displacement(self):
        def event(names):
            return pd.DataFrame(dict(mode=["dip"],picks=[names]),index=["2025-01-06"])
        ref = event("a b c d e")
        first = event("a b c f g")
        second = event("a b d g h")
        members = set("abcdgh")
        row = compare(ref,first,second,members).iloc[0]
        self.assertEqual((row.inside,row.actual),(4,3))
        self.assertEqual((row.added,row.removed,row.displaced),("d","c","c"))
        with self.assertRaises(AssertionError):
            compare(ref,first,second,set("abc"))


if __name__=="__main__":
    unittest.main()
