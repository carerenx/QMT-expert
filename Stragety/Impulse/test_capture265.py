# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_capture265.py. Synthetic inputs, no network."""
from contextlib import redirect_stdout
from datetime import timedelta
from decimal import Decimal
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import capture265 as c
import review265 as r
from counter_quote_core import instant


class TestWindow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(redirect_stdout(io.StringIO()))
        root = Path(temp.name)
        stocks = sorted(c.CODES[1:])
        self.plan = dict(day=c.DAY, asof="2026-12-29", hold_state="unknown", archive_passed=False,
                         orders_allowed=False, dip=stocks, jump=stocks[9:]+stocks[:9],
                         dip_ratio="24426/24925", jump_ratio="81549/79760")
        source = root/"plan.json"
        source.write_bytes(c.encode(self.plan))
        self.clock = c.window("early")[0]
        for module, key, value in [(c, "OUT", root/"v265"), (c, "LADDER", source),
                                   (c, "PRIOR", c.digest(source.read_bytes())),
                                   (c.archive125, "OUT", root/"v125"), (c.archive125, "CHAIN", root/"v116"),
                                   (c.archive125, "now", lambda: self.clock)]:
            self.enterContext(patch.object(module, key, value))
        c.OUT.mkdir()
        self.mapping = {v: k for k, v in c.archive125.jobs("close").items()}
        self.network = self.enterContext(patch.object(c.urllib.request, "urlopen", side_effect=self.reply))
        fake = SimpleNamespace(returncode=0, stdout=b"next 2026-12-28 close parent fixture")
        self.check = self.enterContext(patch.object(c.archive125.subprocess, "run", return_value=fake))
        self.fingerprint = c.program()

    def reply(self, url, timeout):
        self.assertIn(timeout, (8, 10))
        name = self.mapping[url]
        code = name[:6]
        symbol = ("sh" if code[0] in "56" else "sz") + code
        if name.endswith("_minute.json"):
            ticks = [f"{instant(c.DAY, i):%H%M} 10 {100*(i+1)} {100000*(i+1)}" for i in range(41)]
            part = dict(date="20261230", prec="10", data=ticks)
            result = dict(code=0, data={symbol: dict(data=[part])})
        elif name.endswith("_five.json"):
            result = [dict(day=c.DAY+" 10:00:00", close="10", low="9", high="11", volume="50000")]
        elif name.endswith("_daily.json"):
            result = dict(code=0, data={symbol: dict(day=[[c.DAY, "10", "10", "11", "9", "50000"]])})
        else:
            result = [dict(day=c.DAY, open="10", high="11", low="9", close="10", volume="5000000")]
        return io.BytesIO(c.encode(result))

    def run_stage(self, stage):
        self.clock = c.window(stage)[0]
        return c.attempt(stage, self.plan, self.fingerprint)

    def test_all_windows_and_replay(self):
        for stage in c.CLOCK:
            self.assertEqual(self.run_stage(stage), "ok")
            self.assertEqual(self.run_stage(stage), "skipped")
        self.assertEqual(self.network.call_count, 782)
        self.assertEqual(self.check.call_count, 2)
        self.assertFalse(c.archive125.CHAIN.exists())
        data = r.inspect()
        self.assertTrue(data["verified_all"], data["errors"])
        self.assertEqual(data["early"]["conditional"], "cash")
        self.assertEqual(data["hypothetical_overlap"], dict(dip=5, jump=5))
        self.assertFalse(data["ten"]["orders_allowed"])
        self.assertEqual(data["first_vs_close"], {})
        self.assertEqual(data["second_vs_close"], {})
        self.assertEqual(data["changes"], {})
        self.assertEqual(self.network.call_count, 782)
        (c.OUT/"first/510300.json").write_bytes(b"{}")
        report = r.inspect()
        self.assertEqual(report["status"]["first"], "invalid")
        self.assertFalse(report["verified_all"])
        self.assertNotIn("changes", report)

    def test_boundaries_and_stopped(self):
        for stage in c.CLOCK:
            bounds = c.window(stage)
            for when in (bounds[0]-timedelta(microseconds=1), bounds[1], bounds[0]+timedelta(days=1)):
                self.clock = when
                self.assertEqual(c.attempt(stage, self.plan, self.fingerprint), "skipped")
            self.assertFalse((c.OUT/stage).exists())
        (c.OUT/"STOP").touch()
        self.assertEqual(self.run_stage("early"), "skipped")
        self.assertEqual(c.wait_for_day(self.plan, self.fingerprint), "stopped")
        self.network.assert_not_called()

    def test_late_response_excluded(self):
        folder = c.OUT/"first"
        folder.mkdir()
        self.clock = c.window("first")[0]

        def late(url, timeout):
            self.clock = c.window("first")[1]
            return self.reply(url, timeout)

        self.network.side_effect = late
        row = c.fetch("first", folder, "510300")
        self.assertTrue((folder/"510300.json").exists())
        self.assertIn("late", row["error"])

    def test_failure_cannot_be_retried_or_leak_to_second(self):
        self.network.side_effect = TimeoutError("simulated failure")
        self.assertEqual(self.run_stage("first"), "failed")
        self.network.side_effect = self.reply
        self.assertEqual(self.run_stage("first"), "skipped")
        self.assertEqual(self.run_stage("second"), "ok")
        self.assertEqual(self.network.call_count, 40)
        self.assertNotIn("changes", r.inspect())

    def test_waking_late_never_uses_next_window_as_early(self):
        self.clock = c.window("early")[1]
        calls = []

        def advance(seconds):
            self.clock = c.window("morning")[0]

        def record(stage):
            calls.append(stage)
            path = c.archive125.OUT/c.DAY/stage
            path.mkdir(parents=True)
            (path/"seal.txt").write_text("temporary", encoding="ascii")
            (c.OUT/"STOP").touch()
            return 212

        with patch.object(c.time, "sleep", side_effect=advance), patch.object(c, "archive", side_effect=record):
            self.assertEqual(c.wait_for_day(self.plan, self.fingerprint), "stopped")
        self.assertEqual(calls, ["morning"])
        self.assertEqual(r.read_json(c.OUT/"morning"/"finish.json")["status"], "ok")
        self.assertFalse((c.OUT/"early").exists())
        self.network.assert_not_called()

    @unittest.skipUnless(c.os.name == "nt", "local Windows lock")
    def test_exclusive_waiter_lock_and_release_on_exit(self):
        calls = []

        def test_lock(plan, fingerprint):
            calls.append(1)
            if len(calls) == 1:
                with self.assertRaises(OSError):
                    c.run()
            return "simulated_exit"

        with patch.object(c, "wait_for_day", side_effect=test_lock):
            c.run()
            self.assertEqual(len(calls), 1)
            c.run()
            self.assertEqual(len(calls), 2)
        self.network.assert_not_called()

    def test_empty_body_preserved_and_explained(self):
        def empty(url, timeout):
            if self.mapping[url] == "510300_minute.json":
                return io.BytesIO(b"")
            return self.reply(url, timeout)

        self.network.side_effect = empty
        self.assertEqual(self.run_stage("first"), "failed")
        self.assertEqual(self.network.call_count, 20)
        self.assertEqual((c.OUT/"first/510300.json").read_bytes(), b"")
        self.assertIn("510300", r.inspect()["errors"]["first"])
        self.assertEqual(self.run_stage("first"), "skipped")
        self.assertEqual(self.network.call_count, 20)

    def test_previous_archive_takes_priority(self):
        (c.archive125.OUT/c.DAY/"morning").mkdir(parents=True)
        self.assertEqual(self.run_stage("morning"), "failed")
        self.network.assert_not_called()
        self.check.assert_not_called()

    def test_preparation_is_immutable(self):
        c.LADDER.write_text("{}", encoding="utf8")
        self.assertEqual(self.run_stage("early"), "failed")
        self.network.assert_not_called()

    def test_ranking_and_exact_limits(self):
        values = {k: dict(close=Decimal("10"), reference=Decimal("10"), volume=10000) for k in c.CODES}
        dropped = self.plan["dip"][0]
        values[dropped]["close"] = Decimal("10.93")
        values["510300"]["close"] = Decimal("9.7")
        hint = c.order_hint(self.plan, values)
        self.assertEqual(hint["conditional"], "dip")
        self.assertEqual(hint["groups"]["dip"], self.plan["dip"][1:11])
        self.assertEqual(hint["qualified"], 104)
        values["510300"]["close"] = Decimal("10.3")
        self.assertEqual(c.order_hint(self.plan, values)["conditional"], "jump")

    def test_revision_counts(self):
        a = {k: dict(label="1009", reference=Decimal(10), close=Decimal(10), volume=10000,
                     turnover=Decimal(100000)) for k in c.names("first", self.plan)}
        b = {k: v.copy() for k, v in a.items()}
        name = self.plan["dip"][0]
        b[name]["volume"] = 9900
        self.assertEqual(r.revisions(a, b), {name: ["volume", "lots"]})
        b[name]["reference"] = Decimal("9.99")
        with self.assertRaisesRegex(ValueError, "reference"):
            r.revisions(a, b)
