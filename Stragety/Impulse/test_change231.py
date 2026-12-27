"""V231 historical timing boundaries."""
from types import SimpleNamespace
import unittest
import numpy as np
from change_update_core import rank_at,sequence,trace,updates


class Updates(unittest.TestCase):
    def test_future_session_cannot_change_an_earlier_sheet(self):
        rng = np.random.default_rng(231)
        close = rng.uniform(.94,1.06,size=(40,14))
        names = ["510300"]+[str(n) for n in range(13)]
        m = SimpleNamespace(codes=names,close=close,reference=np.ones_like(close))
        t = 34
        original = sequence(m,t)
        close[t-2:] = np.nan
        for lead in range(3,12):
            self.assertEqual(rank_at(m,t,lead),original[lead])
        with self.assertRaises(ValueError):
            rank_at(m,t,2)
        with self.assertRaises(AssertionError):
            rank_at(m,t,0)

    def test_once_only_and_transient(self):
        tail = [str(n) for n in range(89)]
        codes = list("abcdefghijklmnop")+tail
        ranks = {j:dict(jump=codes,dip=codes) for j in range(1,12)}
        ranks[8] = dict(jump=codes,dip=list("pmabcdefghijklon")+tail)
        ranks[5] = dict(jump=codes,dip=list("pmabcdefghijklon")+tail)
        ranks[1] = dict(jump=codes,dip=list("onabcdefghijklmp")+tail)
        base,rows,first,extra = updates(ranks,set("abcmnop"))
        self.assertEqual(base,["a","b","c"])
        self.assertEqual(first,{"p":8,"m":8,"o":1,"n":1})
        self.assertEqual(rows["daily"],["p","m","o","n"])
        self.assertEqual(rows["last"],["o","n"])
        self.assertEqual(trace("p",extra),[8,5])
        self.assertEqual(trace("a",extra),[])
        self.assertFalse(rows["three"])
