# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_observe286.py. Offline observations."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from check_observe286 import Observe
from review_observe286 import audit, parse, review, terms
from test_timer280 import fixture


class ObserveTest(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.desk = Observe(fixture(), self.root)
        self.first = self.save(20)

    def save(self, i):
        day = self.desk.dates[i]
        path = self.root/(day+".json")
        self.desk.record(day, path)
        return parse(path.read_bytes())

    def test_folder_and_missing_previous(self):
        following = self.save(21)
        checked = list(review(self.root))
        self.assertEqual([x["fresh"] for x in checked], [True, False])
        self.assertEqual([x["left"] for x in checked], [2, 1])
        self.assertEqual(checked[0]["missing_book"], 10)
        self.assertEqual(sum(x["qty"] for x in checked[0]["trial"].values()), 4500)
        with self.assertRaisesRegex(ValueError, "上日"):
            audit(following)

    def test_invalid_previous_dates_and_revisions(self):
        following = self.save(21)
        following["prior"]["000001"][0][2] += 1.
        self.assertEqual(audit(following, self.first)["revisions"], 1)
        following["dates"][0] = "20260227"
        with self.assertRaisesRegex(ValueError, "交易日历"):
            audit(following, self.first)

    def test_no_trading_state_or_extra_name(self):
        s = deepcopy(self.first)
        s["run"] = "LIVE"
        with self.assertRaisesRegex(ValueError, "只接受"):
            audit(s)
        s["run"] = "OBSERVE"
        s["prior"]["000000"] = s["prior"].pop("000001")
        with self.assertRaisesRegex(ValueError, "原105"):
            audit(s)

    def test_clock_and_label(self):
        s = deepcopy(self.first)
        s["captured"] = s["captured"][:11]+"10:05:00"
        with self.assertRaisesRegex(ValueError, "决策跨窗"):
            audit(s)
        self.first["reads"]["1011"]["label"] = self.first["day"]+"101000"
        with self.assertRaisesRegex(ValueError, "标签"):
            audit(self.first)

    def test_tampered_history_and_target_order(self):
        s = deepcopy(self.first)
        s["targets"].reverse()
        with self.assertRaisesRegex(ValueError, "targets"):
            audit(s)
        self.first["snapshot"]["510300"]["ref"] = 10.4
        with self.assertRaisesRegex(ValueError, "mode"):
            audit(self.first)

    def test_preview_edits_and_budget(self):
        for field, value in [("qty", 100), ("limit", 10.5), ("side", -1), ("filled", 100)]:
            s = deepcopy(self.first)
            s["preview"]["orders"][0][field] = value
            with self.assertRaises(ValueError):
                audit(s)
        self.first["budget"]["000001"] -= 1
        with self.assertRaisesRegex(ValueError, "预算"):
            audit(self.first)

    def test_missing_second_is_not_success(self):
        del self.first["reads"]["1011"]
        self.assertIn("1011 缺失或失败", audit(self.first)["issues"])

    def test_report_changed_reference(self):
        s = self.first
        s["reads"]["1011"]["quotes"]["000001"]["ref"] = 10.03
        s["reads"]["1011"]["changed"] = {"000001": ["ref"]}
        del s["reads"]["1011"]["qty_changes"]
        self.assertIn("1011 参考价变化 000001", audit(s)["issues"])

    def test_no_trigger_two_drills(self):
        data = fixture()
        data.bars[20, 30, 0] = [10., 10.01, 9.99, 10., 500000., 5000000.]
        self.desk = Observe(data, self.root)
        s = self.save(20)
        self.assertEqual(audit(s)["drills"], 2)
        s["reads"]["1010"]["drills"]["dip"]["rows"]["000001"]["qty"] = 0
        with self.assertRaisesRegex(ValueError, "演练"):
            audit(s)

    def test_decimal_budget_and_capacity(self):
        quotes = deepcopy(self.first["preview"]["quotes"])
        quotes["000001"]["volume"] = 9999
        quotes["000063"]["volume"] = 10000
        rows = terms(sorted(quotes), "dip", quotes)
        self.assertEqual(rows["000001"]["qty"], 0)
        self.assertEqual(rows["000063"]["qty"], 100)
        self.assertEqual(rows["000157"]["qty"], 400)

    def test_bad_json(self):
        for bad in [b'{"a":1,"a":2}', b'{"x":Infinity}', b'{"y":NaN}']:
            with self.assertRaises(ValueError):
                parse(bad)
