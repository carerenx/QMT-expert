"""Offline minimal-case checks for priority depth and observations."""
import unittest
from change_watch_core import priorities,assess


class Changes(unittest.TestCase):
    def test_boundaries(self):
        names = [str(j) for j in range(105)]
        ranks = dict(dip=names,jump=names[::-1])
        subset = names[5:19]+names[-1:]
        chosen = priorities(ranks,set(subset))
        self.assertEqual(chosen[105],["104","5","6","7","8"])
        self.assertEqual(chosen[5],["104"])
        self.assertEqual(chosen[10],chosen[105])
        self.assertEqual(len(priorities(ranks,names[:37])[105]),13)
        self.assertEqual(priorities(ranks,names[11:33])[10],[])

    def test_missed_and_extra(self):
        row = dict(watch="a b",day="2024-12-03",asof="2024-11-18")
        out = assess(row,set("acdef"),set("abc"))
        self.assertEqual((out["hit"],out["seats"],out["miss"],out["unused"]),(1,2,"c",1))
        with self.assertRaises(AssertionError):
            assess(dict(row,watch="a a"),set("acdef"),set("abc"))
        with self.assertRaises(AssertionError):
            assess(dict(row,asof=row["day"]),set("acdef"),set("abc"))


if __name__=="__main__":
    unittest.main()
