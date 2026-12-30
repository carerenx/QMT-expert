# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_capture279.py. Synthetic clocks and responses."""
from datetime import timedelta
import io
import json
import unittest
from unittest.mock import patch

import capture279 as c
import test_review271 as fixture


class TestSession(unittest.TestCase):
    def setUp(self):
        self.source = fixture.TestReview()
        self.addCleanup(self.source.doCleanups)
        self.source.setUp()
        self.env = self.source.env
        self.respond = self.source.respond
        self.env.network.side_effect = self.reply
        self.special = {}
        self.plan = dict(self.env.plan, day=c.DAY, asof=c.base.DAY, archive_passed=True, status="conditional_only",
                         previous_close=10.)
        root = c.base.OUT.parent
        prior = root/"v278"
        prior.mkdir()
        c.write(prior/"plan.json", c.encode(self.plan))
        lines = ["code,previous_close"]+[code+",10" for code in c.CODES[1:]]
        table = "\n".join(lines).encode()
        c.write(prior/"queue.csv", table)
        for name, value in (("OUT", root/"v279"), ("INPUT", prior), ("QUEUE", c.digest(table)),
                            ("PRIOR", c.digest(c.encode(self.plan)))):
            self.enterContext(patch.object(c, name, value))
        c.OUT.mkdir()
        self.script = c.fingerprint()

    def reply(self, url, timeout):
        original = self.respond(url, timeout).read()
        raw = original.replace(b"20261230", b"20261231").replace(b"2026-12-30", b"2026-12-31")
        key = self.env.mapping[url]
        if key in self.special:
            raw = self.special[key](raw)
        return io.BytesIO(raw)

    def step(self, stage, expected="ok"):
        self.env.clock = c.window(stage)[0]
        actual = c.attempt(stage, self.script)
        if actual != expected:
            self.fail(str(c.read(c.OUT/stage/"finish.json")))

    def test_full_replay(self):
        for stage in c.base.CLOCK:
            self.step(stage)
            self.step(stage, "skipped")
        self.assertEqual(self.env.network.call_count, 782)
        data = c.inspect()
        self.assertEqual(self.env.network.call_count, 782)
        self.assertFalse(c.archive.CHAIN.exists())
        self.assertEqual(data["errors"], {})
        self.assertTrue(data["ten_verified"])
        self.assertFalse(data["orders_allowed"])
        self.assertEqual(data["results"]["morning"]["conditional"], "cash")
        self.assertEqual(data["first_vs_close"], {})
        self.assertEqual(data["second_vs_close"], {})
        for mode in c.base.SIDES:
            self.assertEqual(data["early_vs_ten"][mode], dict(same_order=True, overlap=5))
            first = data["results"]["first"][mode]
            self.assertEqual((first["positive"], first["five_levels"]), (5, 5))
            self.assertTrue(all(v["shares"] == 100 for v in first["evidence"].values()))
            second = data["results"]["second"][mode]
            self.assertTrue(all(v["second_covered"] for v in second["evidence"].values()))

    def test_zero_bytes_never_retried(self):
        self.special["600660_five.json"] = lambda data: b""
        self.step("morning", "failed")
        self.step("morning", "skipped")
        self.step("first")
        report = c.inspect()
        self.assertFalse(report["ten_verified"])
        self.assertEqual(report["results"]["first"]["reason"], "missing_morning")
        self.assertEqual(self.env.network.call_count, 232)
        self.assertFalse((c.OUT/"morning/result.json").exists())

    def test_disagreeing_directions(self):
        self.special["510300_five.json"] = lambda data: c.encode([dict(json.loads(data)[0], close="10.5")])
        self.step("morning", "failed")
        self.assertIn("direction disagreement", c.inspect()["errors"]["morning"])
        self.assertEqual(c.read(c.OUT/"morning/finish.json")["source"]["count"], 212)

    def test_changed_reference(self):
        self.special["600660_minute.json"] = lambda raw: raw.replace(b'"prec": "10"', b'"prec": "10.01"')
        self.step("morning", "failed")
        self.assertIn("unexpected reference", c.inspect()["errors"]["morning"])

    def test_cannot_replace_first(self):
        self.step("morning")
        self.step("second")
        data = c.inspect()
        self.assertTrue(data["ten_verified"])
        self.assertEqual(data["results"]["second"]["reason"], "missing_first")
        self.assertNotIn("early_vs_ten", data)

    def test_async_and_moved(self):
        names = self.plan["dip"]
        self.source.stale.add((10, names[0]))
        self.source.jump.add(names[1])
        for stage in ("morning", "first", "second"):
            self.step(stage)
        result = c.inspect()["results"]
        self.assertEqual(result["first"]["same"], 18)
        self.assertEqual(result["second"]["comparable"], 18)
        rows = result["second"]["dip"]["evidence"]
        self.assertEqual(rows[names[0]]["status"], "unverified")
        self.assertFalse(rows[names[1]]["second_covered"])
        self.assertEqual(rows[names[1]]["shares"], result["first"]["dip"]["evidence"][names[1]]["shares"])

    def test_late_calculation(self):
        save = c.write
        def delayed(path, body):
            save(path, body)
            if path.name == "result.json":
                self.env.clock = c.window("morning")[1]
        with patch.object(c, "write", delayed):
            self.step("morning", "late")
        self.assertFalse(c.inspect()["ten_verified"])
        self.step("first")
        self.assertEqual(c.inspect()["results"]["first"]["reason"], "missing_morning")

    def test_changed_result(self):
        self.step("morning")
        self.step("first")
        (c.OUT/"morning/result.json").write_text("{}", encoding="utf8")
        report = c.inspect()
        self.assertEqual(report["status"]["morning"], "invalid")
        self.assertEqual(report["status"]["first"], "invalid")
        self.assertFalse(report["ten_verified"])

    def test_late_stop_busy_and_changed_input(self):
        self.env.clock = c.window("morning")[0]-timedelta(seconds=1)
        self.assertEqual(c.attempt("morning", self.script), "skipped")
        self.env.clock = c.window("morning")[1]
        self.assertEqual(c.attempt("morning", self.script), "skipped")
        (c.OUT/"STOP").touch()
        self.step("early", "skipped")
        (c.OUT/"STOP").unlink()
        c.folder("morning").mkdir(parents=True)
        self.step("morning", "failed")
        (c.INPUT/"queue.csv").write_text("changed", encoding="utf8")
        self.step("first", "failed")
        self.env.network.assert_not_called()

    def test_busy_lock_and_release_on_stop(self):
        waits = []
        def stop_on_sleep(seconds):
            waits.append(seconds)
            with self.assertRaises(OSError):
                c.run()
            (c.OUT/"STOP").touch()
        self.env.clock = c.window("early")[0]-timedelta(seconds=10)
        with patch.object(c.time, "sleep", stop_on_sleep):
            for count in (1, 2):
                c.run()
                self.assertEqual(len(waits), count)
                (c.OUT/"STOP").unlink()
        self.assertTrue(all(c.read(p)["status"] == "stopped" for p in c.OUT.glob("run-*-end.json")))
        self.env.network.assert_not_called()

    def test_candidate_disagreement_is_not_a_valid_morning(self):
        code = self.plan["dip"][0]
        self.special[code+"_five.json"] = lambda data: c.encode([dict(json.loads(data)[0], close="10.93")])
        self.step("morning", "failed")
        self.assertIn("candidate disagreement", c.inspect()["errors"]["morning"])

    def test_zero_size_is_not_covered(self):
        self.step("morning")
        code = self.plan["jump"][0]
        self.special[code+"_minute.json"] = lambda raw: raw.replace(b"1009 10 4000 4000000",
                                                                      b"1009 10 3900 3900000")
        self.step("first")
        row = c.inspect()["results"]["first"]["jump"]["evidence"][code]
        self.assertEqual(row["shares"], 0)
        self.assertEqual(row["status"], "no_quantity")
        self.assertNotIn("covered", row)

    def test_successful_ten_without_early_and_without_actual_trigger(self):
        self.special["600660_five.json"] = lambda data: c.encode([dict(json.loads(data)[0], close="10.01")])
        self.step("morning")
        result = c.inspect()["results"]["morning"]
        self.assertEqual(result["different_prices"], 1)
        self.assertEqual(result["groups"], result["five"]["groups"])
        self.assertFalse(result["five"]["orders_allowed"])
        (c.folder("morning")/"600660_five.json").write_bytes(b"[]")
        self.assertFalse(c.inspect()["ten_verified"])
