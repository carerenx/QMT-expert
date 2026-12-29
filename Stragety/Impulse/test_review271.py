# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_review271.py. No network."""
import io
import json
import unittest

import capture265 as c
import review271 as review
import test_capture265 as clock
import test_public270 as example


class TestReview(unittest.TestCase):
    def setUp(self):
        self.env = clock.TestWindow()
        self.addCleanup(self.env.doCleanups)
        self.env.setUp()
        self.env.network.side_effect = self.respond
        self.stale = set()
        self.jump = set()

    def respond(self, url, timeout):
        buf = self.env.reply(url, timeout)
        minute = self.env.clock.minute
        if minute not in (10, 11):
            return buf
        body = json.loads(buf.read())
        symbol = next(iter(body["data"]))
        code = symbol[2:]
        fields = body["data"][symbol]
        tick = example.fixture()["data"][example.SYMBOL]["qt"][example.SYMBOL]
        tick[2] = code
        shown = minute-1 if (minute, code) in self.stale else minute
        tick[30] = "2026123010%02d01" % shown
        if minute == 11 and code in self.jump:
            for n in range(9, 29, 2):
                tick[n] = str(round(float(tick[n])+.30, 2))
            tick[3] = "10.30"
            tick[35] = "10.30/6200/6200000"
            fields["data"][0]["data"][39] = "1009 10.30 4000 4000000"
        fields["qt"] = {symbol: tick}
        return io.BytesIO(c.encode(body))

    def run_stages(self, *stages):
        for stage in stages:
            self.assertEqual(self.env.run_stage(stage), "ok")
        count = self.env.network.call_count
        data = review.inspect()
        self.assertEqual(self.env.network.call_count, count)
        self.assertFalse(data["orders_allowed"])
        self.assertFalse(data["terminal_verified"])
        return data

    def test_complete_without_actual_signal(self):
        data = self.run_stages("morning", "first", "second")
        self.assertEqual(data["errors"], {})
        self.assertEqual(self.env.network.call_count, 252)
        self.assertEqual(data["conditional_direction"], "cash")
        self.assertTrue(data["timely_38"])
        self.assertEqual(data["comparable"], 19)
        for side in ("dip", "jump"):
            case = data[side+"_case"]
            self.assertTrue(case["hypothetical"])
            self.assertEqual(case["positive"], 5)
            self.assertEqual(case["five_levels"], 5)
            self.assertTrue(all(v["second_covered"] for v in case["evidence"].values()))

    def test_late_first_does_not_get_replaced(self):
        code = self.env.plan["dip"][0]
        self.stale.add((10, code))
        data = self.run_stages("morning", "first", "second")
        self.assertFalse(data["timely_38"])
        self.assertEqual(data["sample"]["first"]["prior"], 1)
        self.assertEqual(data["comparable"], 18)
        self.assertEqual(data["dip_case"]["checked"], 4)
        self.assertNotIn("second_covered", data["dip_case"]["evidence"][code])

    def test_missing_first(self):
        data = self.run_stages("morning", "second")
        self.assertNotIn("dip_case", data)
        self.assertNotIn("comparable", data)
        self.assertFalse(data["timely_38"])

    def test_no_morning_signal_inferred_from_books(self):
        data = self.run_stages("first", "second")
        self.assertTrue(data["timely_38"])
        self.assertNotIn("conditional_direction", data)
        self.assertNotIn("jump_case", data)

    def test_higher_second_price_is_not_used_to_reprice_first(self):
        code = self.env.plan["dip"][0]
        self.jump.add(code)
        data = self.run_stages("morning", "first", "second")
        self.assertEqual(data["buy"]["lost"], [code])
        self.assertEqual(data["buy"]["fixed_depth_changed"], 1)
        self.assertEqual(data["sell"]["coverage_changed"], 1)
        seat = data["dip_case"]["evidence"][code]
        self.assertTrue(seat["covered"])
        self.assertFalse(seat["second_covered"])

    def test_missing_stock_excludes_whole_case(self):
        group = self.env.plan["dip"][:5]
        morning = ({}, dict(groups=dict(dip=group)))
        data = review.scenario(None, "dip", morning, dict(rows={c: {} for c in group[1:]}), {})
        self.assertEqual(data["missing"], [group[0]])
        self.assertEqual(data["status"], "unavailable")

    def test_changed_or_failed_archive(self):
        self.run_stages("first", "second")
        path = c.OUT/"first"/(self.env.plan["dip"][0]+".json")
        path.write_bytes(b"{}")
        data = review.inspect()
        self.assertFalse(data["timely_38"])
        self.assertIn("first", data["errors"])
        self.assertNotIn("comparable", data)
