# 离线测试 python Stragety/Impulse/test_lots127.py。见 V127.md。
import unittest
import numpy as np
from Impulse_v127_lots import reserve,independent


class LotTests(unittest.TestCase):
    def setUp(self):
        self.names = list(range(5))
        self.ref = np.array([85.,60.,10.,10.,10.])
        self.bars = np.ones((5,6))
        self.bars[:,3] = self.ref

    def test_budget(self):
        b = reserve(self.names,6000,self.bars,self.ref,True)
        self.assertAlmostEqual(sum(b.values()),30000)
        self.assertGreater(b[0],8500)
        self.assertGreater(b[1],6000)
        self.assertAlmostEqual(b[2],b[4])

    def test_fallback(self):
        for slot in (1000,10000):
            self.assertEqual(reserve(self.names,slot,self.bars,self.ref,True),dict.fromkeys(self.names,slot))
        self.bars[3,4] = 0
        self.assertEqual(reserve(self.names,6000,self.bars,self.ref,True),dict.fromkeys(self.names,6000))

    def test_crosscheck(self):
        rng = np.random.default_rng(127)
        for i in range(200):
            names = self.names[:i%5+1]
            ref = rng.uniform(3,90,5)
            self.bars[:,3] = ref*rng.uniform(.95,1.05,5)
            args = (names,6000,self.bars,ref,bool(i%2))
            a = reserve(*args)
            b = independent(*args)
            self.assertLessEqual(sum(a.values()),6000*len(names)+1e-8)
            for j in names:
                self.assertAlmostEqual(a[j],b[j])


if __name__=="__main__":
    unittest.main()
