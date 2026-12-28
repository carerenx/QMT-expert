# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_quantity249.py"。见V249.md。
import unittest

import pandas as pd

from quantity_review_core import attempts_by_day, summarize


class QuantityTest(unittest.TestCase):
    def test_same_unfilled_lot_is_not_added_twice(self):
        item = summarize([(41,52,300,200), (52,63,100,0)])
        self.assertEqual(item["gap"], 100)
        self.assertEqual(item["unfilled_sum"], 200)
        self.assertEqual(item["peak"], 300)

    def test_size_changes_and_splits(self):
        item = summarize([(41,52,300,100), (52,54,300,300), (54,65,300,100)])
        self.assertEqual(item["peak"], 700)
        self.assertEqual(item["gap"], 200)
        self.assertEqual(summarize([(41,52,300,0), (52,54,200,200)])["gap"], 100)
        self.assertEqual(summarize([(41,52,300,100), (52,54,200,200)])["gap"], 0)

    def test_bad_order_or_unsettled_replacement(self):
        for attempts in ([], [(41,52,300,400)], [(41,53,300,100), (52,65,200,0)],
                         [(41,52,200,1)], [(41,41,100,0)]):
            with self.assertRaises(ValueError):
                summarize(attempts)

    def test_trade_detail_must_arrive_before_reissue(self):
        day = "2026-06-10"
        orders = pd.DataFrame([(day,41,"600176",1,300,200,40.,20.), (day,52,"600176",1,100,0,0.,0.)],
                              columns="date minute code side submit qty price fee".split())
        fills = pd.DataFrame([(day,"600176",41,51,200,40.,20.,53)],
                             columns="date code start minute qty price fee detail".split())
        with self.assertRaises(ValueError):
            summarize(attempts_by_day(orders, fills, 10)[day,"600176"])
        orders.loc[1, "minute"] = 53
        self.assertEqual(summarize(attempts_by_day(orders, fills, 10)[day,"600176"])["gap"], 100)
        with self.assertRaises(ValueError):
            attempts_by_day(orders, fills.iloc[:0], 10)
        with self.assertRaises(ValueError):
            attempts_by_day(orders, pd.concat([fills, fills]), 10)


if __name__ == "__main__":
    unittest.main()
