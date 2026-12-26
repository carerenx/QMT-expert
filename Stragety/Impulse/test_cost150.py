# 离线测试 python Stragety/Impulse/test_cost150.py。比较预算变化对目标集合的影响，见 V150.md。
from itertools import combinations,permutations
import unittest
from cost_order_core import ByCost
from shortage_core import Shortage,distribute


def selected(allocator,cost,budget):
    order = allocator.order(list(cost),cost)
    assigned = distribute(order,cost,budget/len(cost))
    return {k for k,v in assigned.items() if v>0}


class CostFirst(unittest.TestCase):
    def test_adding_cash_keeps_selected_names(self):
        allocator = ByCost([],None)
        for costs in permutations([2,3,5,7,11]):
            last = set()
            mapping = dict(enumerate(costs))
            for total in range(30):
                chosen = selected(allocator,mapping,total)
                self.assertTrue(chosen>=last)
                self.assertLessEqual(sum(costs[k] for k in chosen),total)
                if len(chosen)<5:
                    self.assertFalse(any(sum(g)<=total for g in combinations(costs,len(chosen)+1)))
                last = chosen

    def test_equal_cost_preserves_rank(self):
        allocator = ByCost([],None)
        self.assertEqual(selected(allocator,{"b":2,"a":2,"c":1},3),{"b","c"})

    def test_original_replacement_and_control(self):
        cost = {"a":9,"b":7,"c":3}
        baseline = Shortage([],None)
        alternate = ByCost([],None)
        self.assertEqual(selected(baseline,cost,11),{"b","c"})
        self.assertEqual(selected(baseline,cost,12),{"a","c"})
        self.assertEqual(selected(alternate,cost,12),{"b","c"})
        self.assertEqual(selected(alternate,cost,19),set(cost))


if __name__=="__main__":
    unittest.main()
