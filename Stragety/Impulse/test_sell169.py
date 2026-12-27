# 离线合成核验 python Stragety/Impulse/test_sell169.py。无实盘入口，见 V169.md。
from collections import defaultdict
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from rematch_core import Router


class MaskTest(unittest.TestCase):
    def trial(self,side,price,allowed,expect):
        code = "600001"
        bars = np.zeros((1,100,1,6))
        bars[0,40,0] = [price,price,price,price,30000,price*30000]
        m = SimpleNamespace(days=pd.DatetimeIndex(["2022-11-23"]),bars=bars,reference=np.array([[10.]]),
                            sell_tax=np.array([.001]))
        router = Router(10,early=True)
        router.begin(m,0,True,{code:0})
        queue = defaultdict(list)
        limit = price
        router.place(40,("40/"+code,code,side,100,limit),"sell" if allowed else "strict",queue)
        for t in range(41,51):
            router.advance(t,queue)
        book,cash = router.close(30000.)
        self.assertEqual(len(book),1)
        self.assertEqual(book[0][6],expect)
        self.assertGreater(cash,0.)
        a = SimpleNamespace(date=m.days[0],minute=40,code=code,submit=100,qty=expect,side=side,limit=limit)
        options = SimpleNamespace(stress=True,flat_rule="sell",flat_codes=[code] if allowed else [])
        self.assertEqual(router.reprice(m,0,0,a,options),price if expect else 0.)
        self.assertFalse(router.audit)

    def test_upper_sell(self):
        self.trial(-1,11.,True,-100)
        self.trial(-1,11.,False,0)

    def test_adverse_side(self):
        self.trial(-1,9.,True,0)
        self.trial(1,11.,True,0)
        self.trial(1,9.,True,0)

    def test_small_change(self):
        self.trial(-1,10.4,False,-100)
        self.trial(-1,10.4,True,-100)


if __name__=="__main__":
    unittest.main()
