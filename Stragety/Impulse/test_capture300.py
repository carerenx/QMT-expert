# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_capture300.py。见V300.md。合成时钟及行情。"""
import csv
from dataclasses import replace
from datetime import timedelta
import io
import json
import unittest
from unittest.mock import patch

from capture300 import SESSION
import public_session_core as c
import test_review271 as fixture


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.source = fixture.TestReview()
        self.addCleanup(self.source.doCleanups)
        self.source.setUp()
        self.env = self.source.env
        self.env.network.side_effect = self.reply
        self.special = {}
        self.plan = dict(self.env.plan, day=SESSION.day, asof=SESSION.asof, archive_passed=True,
                         status="conditional_only", previous_close=10.)
        root = c.archive.OUT.parent
        prior = root/"prior"
        prior.mkdir()
        raw = c.encode(self.plan)
        table = "\n".join(["code,previous_close"]+[code+",10" for code in c.CODES[1:]]).encode()
        c.write(prior/"plan.json", raw)
        c.write(prior/"queue.csv", table)
        self.s = replace(SESSION, out=root/"v300", prior=prior, plan_hash=c.digest(raw), queue_hash=c.digest(table))
        self.s.out.mkdir()
        self.script = self.s.fingerprint()

    def reply(self, url, timeout):
        original = self.source.respond(url, timeout).read()
        raw = original.replace(b"20261230", b"20270104").replace(b"2026-12-30", b"2027-01-04")
        key = self.env.mapping[url]
        if key in self.special:
            raw = self.special[key](raw)
        return io.BytesIO(raw)

    def step(self, stage, expected="ok"):
        self.env.clock = self.s.window(stage)[0]
        actual = self.s.attempt(stage, self.script)
        if actual != expected:
            self.fail(str((stage, actual, c.read(self.s.out/stage/"finish.json"))))

    def test_all_slots_and_no_signal(self):
        for stage in c.CLOCK:
            self.step(stage)
            self.step(stage, "skipped")
        report = self.s.inspect()
        self.assertEqual(self.env.network.call_count, 782)
        self.env.check.assert_not_called()
        self.assertFalse(c.archive.CHAIN.exists() or c.archive.OUT.exists())
        self.assertEqual(report["errors"], {})
        self.assertTrue(report["ten_verified"])
        self.assertFalse(report["orders_allowed"])
        self.assertEqual(report["hold_state"], "unknown")
        result = report["results"]
        self.assertEqual(result["morning"]["observed_direction"], "cash")
        self.assertEqual(result["morning"]["observed_five"], [])
        self.assertEqual(report["first_vs_close"], {})
        self.assertEqual(report["second_vs_close"], {})
        for stage in ("first", "second"):
            self.assertIsNone(result[stage]["observed_side"])
            for side in c.SIDES:
                self.assertEqual(result[stage][side]["positive"], 5)
                self.assertTrue(result[stage][side]["hypothetical"])

    def trigger(self, value, side):
        self.special["510300_minute.json"] = lambda body: body.replace(b"1000 10 ", b"1000 "+value.encode()+b" ")
        self.special["510300_five.json"] = lambda body: c.encode([dict(json.loads(body)[0], close=value)])
        for stage in ("morning", "first", "second"):
            self.step(stage)
        result = self.s.inspect()["results"]
        self.assertEqual(result["morning"]["observed_five"], self.plan[side][:5])
        self.assertEqual(result["morning"]["observed_direction"], side)
        self.assertEqual(result["morning"]["remaining_before"], 0)
        for stage in ("first", "second"):
            self.assertEqual(result[stage]["observed_side"], side)
            self.assertTrue(result[stage][side]["hypothetical"])
        for code, row in result["second"][side]["evidence"].items():
            self.assertTrue(row["second_covered"])
            self.assertEqual(row["shares"], result["first"][side]["evidence"][code]["shares"])

    def test_dip(self):
        self.trigger("9.70", "dip")

    def test_jump(self):
        self.trigger("10.30", "jump")

    def test_frozen_queue_and_fund_ticks(self):
        table = (c.HERE/"V298_queue.csv").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(c.digest(table), SESSION.queue_hash)
        stocks = list(csv.DictReader(io.StringIO(table.decode("utf8"))))
        refs = {r["code"]: r["previous_close"] for r in stocks}
        refs["510300"] = "4.067"
        plan = dict(self.plan, previous_close=4.067, dip_ratio="97872/101675", jump_ratio="40877/40670")
        for side in c.SIDES:
            plan[side] = [r["code"] for r in sorted(stocks, key=lambda r: int(r[side]))]
        expected = dict(dip=["002456", "600588", "603501", "600183", "600392"],
                        jump=["600570", "600489", "002456", "600690", "600085"], cash=[])
        path = self.s.out/"fixture"
        path.mkdir()
        c.write(path/"queue.csv", table)
        c.write(path/"plan.json", c.encode(plan))
        study = replace(self.s, prior=path, queue_hash=SESSION.queue_hash, plan_hash=c.digest(c.encode(plan)))
        sample = set(c.names("first", plan))
        self.assertEqual(len(sample), 20)
        self.assertTrue({"000938", "600536", "510300"} <= sample)
        self.assertFalse({"002371", "601633"} & sample)

        def simulated(url, timeout):
            key = self.env.mapping[url]
            code = key[:6]
            raw = self.reply(url, timeout).read()
            price = fund if code == "510300" else refs[code]
            if key.endswith("_minute.json"):
                packet = json.loads(raw)
                symbol = next(iter(packet["data"]))
                record = packet["data"][symbol]["data"][0]
                record["prec"] = refs[code]
                record["data"] = [s.replace(" 10 ", " "+price+" ", 1) for s in record["data"]]
                return io.BytesIO(c.encode(packet))
            return io.BytesIO(c.encode([dict(json.loads(raw)[0], close=price, low=price, high=price)]))

        self.env.network.side_effect = simulated
        for fund, mode in (("3.914", "dip"), ("3.915", "cash"), ("4.087", "cash"), ("4.088", "jump")):
            self.s = replace(study, out=path/fund)
            self.s.out.mkdir()
            self.step("morning")
            result = self.s.inspect()["results"]["morning"]
            self.assertEqual(result["observed_direction"], mode)
            self.assertEqual(result["observed_five"], expected[mode])
            self.assertEqual(result["qualified"], 95)
        self.assertEqual(self.env.network.call_count, 848)

    def test_missing_pair_once(self):
        self.special["600660_five.json"] = lambda data: b""
        self.step("morning", "failed")
        self.step("morning", "skipped")
        self.step("first")
        self.special.clear()
        self.step("close")
        report = self.s.inspect()
        self.assertFalse(report["ten_verified"])
        self.assertEqual(report["results"]["first"]["reason"], "missing_morning")
        self.assertEqual(self.env.network.call_count, 656)

    def test_wrong_day_and_no_replacement(self):
        self.special["510300_minute.json"] = lambda body: body.replace(b"20270104", b"20261231")
        self.step("morning", "failed")
        self.special.clear()
        self.step("second")
        self.assertEqual(self.s.inspect()["results"]["second"]["reason"], "missing_first")

    def test_disagree(self):
        self.special["510300_five.json"] = lambda body: c.encode([dict(json.loads(body)[0], close="10.5")])
        self.step("morning", "failed")
        self.assertIn("direction disagreement", self.s.inspect()["errors"]["morning"])

    def test_different_top_five(self):
        code = self.plan["dip"][0]
        self.special[code+"_five.json"] = lambda body: c.encode([dict(json.loads(body)[0], close="10.93")])
        self.step("morning", "failed")
        self.assertIn("candidate disagreement", self.s.inspect()["errors"]["morning"])

    def test_different_reference(self):
        self.special["600660_minute.json"] = lambda raw: raw.replace(b'"prec": "10"', b'"prec": "10.01"')
        self.step("morning", "failed")
        self.assertIn("unexpected reference", self.s.inspect()["errors"]["morning"])

    def test_close_failure_keeps_valid_ten(self):
        self.step("morning")
        self.special["600660_cross.json"] = lambda data: c.encode([dict(json.loads(data)[0], open="10.1")])
        self.step("close", "failed")
        report = self.s.inspect()
        self.assertTrue(report["ten_verified"])
        self.assertIn("daily mismatch", report["errors"]["close"])

    def test_bad_program_or_clock_or_queue(self):
        self.env.clock = self.s.window("early")[0]
        self.assertEqual(self.s.attempt("early", "bad"), "failed")
        broken = replace(self.s, clock_hash="bad")
        with self.assertRaises(ValueError):
            broken.wait()
        table = self.s.branches.read_bytes().replace(b"11,1,0,0", b"11,1,0,2").replace(b"\r\n", b"\n")
        path = self.s.out/"bad.csv"
        c.write(path, table)
        with self.assertRaisesRegex(ValueError, "calendar"):
            replace(self.s, branches=path, clock_hash=c.digest(table)).inputs()
        (self.s.prior/"queue.csv").write_text("changed", encoding="utf8")
        self.step("morning", "failed")
        self.env.network.assert_not_called()

    def test_expiry_and_duplicate(self):
        for stage in c.CLOCK:
            bounds = self.s.window(stage)
            for now in (bounds[0]-timedelta(seconds=1), bounds[0]-timedelta(days=1), bounds[1]):
                self.env.clock = now
                self.assertEqual(self.s.attempt(stage, self.script), "skipped")
        (c.archive.OUT/self.s.day/"morning").mkdir(parents=True)
        self.step("morning", "skipped")
        (c.archive.CHAIN/self.s.day/"close").mkdir(parents=True)
        self.step("close", "skipped")
        self.env.network.assert_not_called()

    def test_changed_artifact(self):
        self.step("morning")
        self.step("first")
        (self.s.out/"morning/600660_five.json").write_bytes(b"[]")
        data = self.s.inspect()
        self.assertFalse(data["ten_verified"])
        self.assertEqual(data["status"]["morning"], "invalid")
        self.assertEqual(data["status"]["first"], "invalid")

    def test_late_result(self):
        original = c.write
        def late(path, raw):
            original(path, raw)
            if path.name == "result.json":
                self.env.clock = self.s.window("morning")[1]
        with patch.object(c, "write", late):
            self.step("morning", "late")
        self.assertFalse(self.s.inspect()["ten_verified"])

    def test_exclusive_lock_stop(self):
        self.env.clock = self.s.window("early")[0]-timedelta(seconds=10)
        def interrupt(seconds):
            self.assertEqual(seconds, 10)
            with self.assertRaises(OSError):
                self.s.wait()
            c.main(self.s, ["stop"])
        with patch.object(c.time, "sleep", interrupt):
            self.s.wait()
        self.assertEqual(c.read(next(self.s.out.glob("run-*-end.json")))["status"], "stopped")
        self.env.network.assert_not_called()

    def test_wake_after_morning(self):
        self.env.clock = self.s.window("second")[0]
        def fast_forward(seconds):
            self.env.clock = self.s.window("close")[0]
        with patch.object(c.time, "sleep", fast_forward):
            self.s.wait()
        data = self.s.inspect()
        self.assertEqual(data["status"], dict(early="unclaimed", morning="unclaimed", first="unclaimed",
                                             second="ok", close="ok"))
        self.assertFalse(data["ten_verified"])
        self.assertEqual(self.env.network.call_count, 444)
