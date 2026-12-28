# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_room252.py"。见V252.md。
import unittest
from collections import namedtuple

from price_room_core import boundary, choose

Slot = namedtuple("Slot", "code clock reachable ticks limit")


class PriceRoomTests(unittest.TestCase):
    def test_commission_both_regimes_and_unreachable_boundary(self):
        self.assertEqual(boundary(16674.3227, 55.23, 54., 300)["first_cent"], 5549)
        self.assertEqual(boundary(17843.870509, 6.95, 7., 2500)["first_cent"], 713)
        self.assertFalse(boundary(1500., 10., 10., 100)["reachable"])
        self.assertEqual(boundary(1006.52, 10., 10., 100)["ticks"], 1)

    def test_inconsistent_input_stops(self):
        for args in ((999.,10.,10.,100), (1500.,10.,10.,200), (1500.,10.,10.,90),
                     (1500.,10.,8.,100), (1500.,10.009,10.,100), (float("inf"),10.,10.,100)):
            with self.assertRaises(ValueError):
                boundary(*args)

    def test_distinct_second_and_ties(self):
        rows = [Slot("600004",1,True,1,10.), Slot("600003",2,False,1,50.),
                Slot("600002",4,True,2,10.), Slot("600001",3,True,4,20.)]
        selected = choose(rows)
        self.assertTrue(selected["600001"]["mixed"])
        self.assertTrue(selected["600004"]["mixed"])
        self.assertFalse(selected["600003"]["mixed"])
        self.assertTrue(selected["600003"]["two_clock"])
        self.assertFalse(selected["600002"]["two_price"])
        self.assertEqual(selected, choose(rows[::-1]))
        self.assertTrue(all(choose(rows[:1])["600004"].values()))


if __name__ == "__main__":
    unittest.main()
