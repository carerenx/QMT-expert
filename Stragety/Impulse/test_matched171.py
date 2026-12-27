# 离线合成核验 python Stragety/Impulse/test_matched171.py。无实盘入口，见V171.md。
import unittest
from collections import Counter
from itertools import combinations
from unittest.mock import patch
from check_matched171 import audit
from matched_core import matched_names


class Matching(unittest.TestCase):
    order = list("abcdefghijk")

    def test_count_equal_weights(self):
        # 每个五元组赋六张等概率票，枚举全部补位下标，核验最终五元组权重一致。
        counts = Counter()
        with patch("matched_core.np.random.default_rng") as rng:
            for old in combinations(self.order,5):
                for index in range(6):
                    rng.return_value.integers.return_value = index
                    result,new = matched_names(self.order,list(old),"d",[1])
                    self.assertEqual(new is None,"d" not in old)
                    self.assertEqual(audit(self.order,list(old),"d","r000",result),10)
                    counts[tuple(result)] += 1
        self.assertEqual(len(counts),252)
        self.assertEqual(set(counts.values()),{11})

    def test_adjacent_moves_when_top_omitted(self):
        prior = self.order[5:10]
        self.assertEqual(audit(self.order,prior,"a","next",self.order[6:]),10)
        with self.assertRaises(AssertionError):
            audit(self.order,prior,"a","next",prior)

    def test_random_must_keep_four(self):
        with self.assertRaises(AssertionError):
            audit(self.order,self.order[:5],"a","r001",self.order[2:7])

    def test_invalid_order(self):
        with self.assertRaises(AssertionError):
            matched_names(self.order,list("acdbe"),"b",[1])

    def test_repeatable(self):
        seed = [171,2,2044,37,20230619]
        first = matched_names(self.order,self.order[:5],"b",seed)
        self.assertEqual(first,matched_names(self.order,self.order[:5],"b",seed))


if __name__=="__main__":
    unittest.main()
