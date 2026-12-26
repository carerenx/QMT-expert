# 离线合成检查 python Stragety/Impulse/test_lots140.py。见 V140.md。
import unittest
import random
from shortage_core import select,distribute,reference


class ShortageTests(unittest.TestCase):
    def test_max_count_before_priority(self):
        self.assertEqual(select([0,1,2],{0:85.,1:60.,2:40.},100.),[1,2])

    def test_prefer_rank_over_cheapest(self):
        self.assertEqual(select([1,0,2],{0:60.,1:65.,2:35.},100.),[1,2])

    def test_no_budget(self):
        self.assertEqual(distribute([0,1],{0:1.,1:2.},0.),{0:0.,1:0.})

    def test_against_exhaustive(self):
        gen = random.Random(140)
        for _ in range(500):
            names = list(range(gen.randint(1,5)))
            gen.shuffle(names)
            cost = {i:gen.randint(100,100000)/100. for i in names}
            slot = gen.randint(0,100000)/100.
            values = distribute(names,cost,slot)
            target = reference(names,cost,slot)
            self.assertLessEqual(sum(values.values()),len(names)*slot+1e-6)
            for j in names:
                self.assertAlmostEqual(values[j],target[j],places=6)
                self.assertLessEqual(values[j],max(slot,cost[j]))
                self.assertTrue(values[j]==0 or values[j]>=cost[j])


if __name__=="__main__":
    unittest.main()
