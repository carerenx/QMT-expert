# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_reference331.py
# 离线检查V331的异源报价、权益预留、委托与成交差异。见V331.md。
from hashlib import sha256
from types import SimpleNamespace
import unittest

import numpy as np
import pandas as pd

from impact331 import compare, signatures
from reference331 import check_day, reserve


class References(unittest.TestCase):
    def day(self, suffix, digest=None):
        text = "date,code,open,high,low,close,preclose,volume,amount,adjustflag,turn,tradestatus\n"+suffix
        blob = text.encode()
        return check_day("2022-08-18", blob, digest or sha256(blob).hexdigest(), {b"sh.600570": "600570"})

    row = "2022-08-18,sh.600570,3,3,3,3,4,100,300,3,0,1\n"

    def test_actual(self):
        self.assertEqual(self.day(self.row)["600570"], (True, 3, 4))

    def test_failures(self):
        for raw in ("", self.row*2, self.row.replace("-18", "-17"), self.row.replace(",4,", ",nan,"),
                    self.row.replace(",3,0,1", ",2,0,1"), self.row.replace(",0,1", ",0,2")):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.day(raw)
        with self.assertRaises(ValueError):
            self.day(self.row, "wrong")

    def test_bonus(self):
        m = SimpleNamespace(days=pd.DatetimeIndex(["20220818"]), codes=["600570", "600000"],
                            div=np.array([[.08, .08]]), split=np.array([[1.3, 1.]]))
        updated = reserve(m)
        np.testing.assert_array_equal(m.div, [[.08, .08]])
        np.testing.assert_array_equal(updated.div, [[.02, .08]])
        with self.assertRaises(ValueError):
            reserve(updated)

    def test_limit_vs_price(self):
        order = dict(side=1, qty=100, limit=20, closed=43, deals={"41": [100, 19.1, 8.]})
        tape = [dict(orders={"a": order})]
        old = signatures(tape)
        order["limit"] = 19.9
        new = signatures(tape)
        self.assertNotEqual(old[0], new[0])
        self.assertEqual(old[1], new[1])
        order["deals"]["41"][2] += .01
        self.assertNotEqual(new[1], signatures(tape)[1])

    def test_tax_must_balance(self):
        row = dict(kind="single", start="20220811", mode="dip", cash=30000, scenario="base",
                   days=13, orders=10, fills=10, actions=1, bonus_base=200, order_hash="a", fill_hash="b", dd=-1.)
        rows = [dict(row, variant=label, net=100.) for label in ("old", "ref", "net")]
        with self.assertRaises(AssertionError):
            compare(rows)
        rows[-1]["net"] -= 12
        self.assertEqual(compare(rows)[0]["bonus_delta"], -12)
