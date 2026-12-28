# -*- coding: utf-8 -*-
# 离线测试 python -m unittest discover -s Stragety/Impulse -p "test_cross246.py"。见V246.md。
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import pandas as pd

from block_names_core import account
from check_cross246 import split


class CrossBalanceTest(unittest.TestCase):
    def test_flat_account_honors_nondefault_opening(self):
        day = "2024-01-05"
        m = SimpleNamespace(days=pd.DatetimeIndex([day]))
        item = SimpleNamespace(first=day, end=day, days=1, cost=0, fills=0, pnl=0)
        with TemporaryDirectory() as tmp:
            p = Path(tmp)
            pd.DataFrame([dict(day=day, picks="")]).to_csv(p/"minutes.csv", index=False)
            pd.DataFrame([dict(day=day, targets=0, cash=56947.64, nav=56947.64, due=0,
                               missing=0, stranded=0)]).to_csv(p/"daily.csv", index=False)
            pd.DataFrame(columns=["date","fee"]).to_csv(p/"fills.csv", index=False)
            self.assertEqual(account(m, p, item, [day], capital=56947.64), {})
            with self.assertRaises(AssertionError):
                account(m, p, item, [day])

    def test_inherited_order_need_not_survive_equalization(self):
        rows = []
        for pool in ("original", "turn7"):
            for source, amount in (("original", 60000.), ("turn7", 57000.), ("fixed", 50000.)):
                gain = .5
                if pool == "turn7":
                    gain += -.01 if source == "fixed" else .02
                rows.append(dict(pool=pool, provider=source, opening=amount, cash=amount*(1+gain),
                                 gain=gain, inherited=.47 if pool == "original" else .50, dd=.15))
        frame = pd.DataFrame(rows)
        result = split(frame)
        self.assertFalse(result["stable"])
        self.assertAlmostEqual(result["balance"], .03)
        self.assertAlmostEqual(result["old_position"], .01)
        self.assertAlmostEqual(result["delta_fixed"], -500.)
        invalid = frame.copy()
        invalid.at[0, "opening"] += 1.
        with self.assertRaises(AssertionError):
            split(invalid)
        with self.assertRaises(AssertionError):
            split(frame.iloc[:-1])
