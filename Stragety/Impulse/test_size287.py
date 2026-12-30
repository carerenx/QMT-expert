# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_size287.py. No real accounts."""
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from check_observe286 import Observe
from size_observe287 import calculate, estimate, positions, records
from test_timer280 import fixture


class SizeTest(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        desk = Observe(fixture(), self.root)
        self.day = desk.dates[20]
        desk.record(self.day, self.root/(self.day+".json"))
        data = records(self.root, self.day)
        self.state = data[0]
        self.info = data[1]
        self.cash = Decimal("50000")
        self.names = self.info["targets"]

    def test_size_uses_first_read_only(self):
        del self.state["reads"]["1011"]
        del self.state["preview"]
        self.state["budget"] = {}
        result = estimate(self.state, self.info, self.cash, {})
        self.assertEqual([r["qty"] for r in result.values()], [900]*5)

    def test_wrong_day_or_future_file(self):
        (self.root/"20260401.json").write_text("invalid", encoding="utf8")
        self.assertEqual(records(self.root, self.day)[1]["day"], self.day)
        with self.assertRaisesRegex(ValueError, "指定日缺失"):
            records(self.root, "20260331")

    def test_duplicate_positions_and_invalid_cash(self):
        with self.assertRaisesRegex(ValueError, "重复"):
            positions(["000001=200", "000001=100"])
        self.assertEqual(positions(["000001=200"]), {"000001": 200})
        for value in ("NaN", "Infinity", "-1"):
            with self.assertRaisesRegex(ValueError, "可用额"):
                estimate(self.state, self.info, Decimal(value), {})

    def test_still_holding_an_exit(self):
        with self.assertRaisesRegex(ValueError, "非目标持股"):
            estimate(self.state, self.info, self.cash, {"600519": 100})

    def test_rotation_requires_correct_minute(self):
        self.info["rotation"] = True
        with self.assertRaisesRegex(ValueError, "1029"):
            estimate(self.state, self.info, self.cash, {})
        batch = deepcopy(self.state["reads"]["1010"])
        batch["start"] = batch["start"].replace("10:10:", "10:29:")
        batch["end"] = batch["start"]
        batch["label"] = self.day+"102800"
        code = self.names[1]
        batch["quotes"][code]["volume"] = 10000
        self.state["rotation_read"] = batch
        result = estimate(self.state, self.info, self.cash, {self.names[0]: 100})
        self.assertEqual(result[self.names[0]]["reason"], "已有持仓")
        self.assertEqual(result[code]["qty"], 100)

    def test_refill_is_about_value_gap(self):
        self.info.update(refill=True, fresh=False, mode="dip")
        held = dict.fromkeys(self.names, 100)
        held[self.names[0]] = 1000
        result = estimate(self.state, self.info, Decimal(6000), held)
        self.assertEqual(result[self.names[0]]["qty"], 0)
        self.assertEqual([r["budget"] for r in list(result.values())[1:]], [1500.]*4)
        self.assertEqual([r["qty"] for r in list(result.values())[1:]], [100]*4)

    def test_small_cash_and_minimum_commission(self):
        before = estimate(self.state, self.info, Decimal("5082.67"), {})
        after = estimate(self.state, self.info, Decimal("5082.68"), {})
        self.assertEqual(before[self.names[0]]["qty"], 0)
        self.assertEqual(after[self.names[0]]["qty"], 100)

    def test_reference_or_amount_flag(self):
        q = self.state["reads"]["1010"]["quotes"]
        q[self.names[0]]["ref"] += .01
        with self.assertRaisesRegex(ValueError, "参考价"):
            estimate(self.state, self.info, self.cash, {})
        q[self.names[0]]["outside"] = True
        with self.assertRaisesRegex(ValueError, "量额"):
            calculate(self.info, q, self.cash, {})

    def test_ordinary_holding_day_no_orders(self):
        self.info["fresh"] = False
        with self.assertRaisesRegex(ValueError, "非新信号"):
            estimate(self.state, self.info, self.cash, {})
