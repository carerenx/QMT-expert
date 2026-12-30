# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_gap292.py。见V292.md。
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from rank_gap292 import ETF, inspect, possible, prefix
from test_clock289 import fixture


class Gap(unittest.TestCase):
    def setUp(self):
        self.s = fixture()[-1]
        for q in self.s["snapshot"].values():
            q["high"] = q["close"]+.01
            q["low"] = q["close"]-.01
        self.codes = sorted(set(self.s["snapshot"])-{ETF})

    def test_missing_behind_boundary(self):
        self.s["targets"] = ["ignored"]
        del self.s["snapshot"][self.codes[5]]
        r = inspect(self.s)
        self.assertEqual(r["depth"], 5)
        self.assertEqual(r["unique_order"], self.codes[:5])
        self.assertFalse(r["orders_allowed"])

    def test_ambiguity_and_known_reference(self):
        code = self.codes[2]
        del self.s["snapshot"][code]
        self.assertEqual(inspect(self.s)["unresolved"], [code])
        self.s["verified_refs"] = {code: 93.35}
        self.assertEqual(inspect(self.s)["unique_order"], [])
        self.s["verified_refs"] = {code: 175.65}
        self.assertEqual(inspect(self.s)["unique_order"], self.codes[:2]+self.codes[3:6])
        self.assertEqual(inspect(self.s)["ruled_out"], [code])

    def test_opening_held_is_separate(self):
        code = self.codes[-1]
        self.s["opening"] = {code: 100}
        del self.s["snapshot"][code]
        r = inspect(self.s)
        self.assertTrue(r["unique_order"])
        self.assertEqual(r["missing_held"], [code])

    def test_two_missing_with_mixed_evidence(self):
        codes = self.codes
        for code in codes[:2]:
            del self.s["snapshot"][code]
        self.s["verified_refs"] = {codes[0]: 112.88}
        r = inspect(self.s)
        self.assertEqual(r["ruled_out"], [codes[0]])
        self.assertEqual(r["unresolved"], [codes[1]])
        self.assertEqual(r["unique_order"], [])

    def test_reference_edges_are_conservative(self):
        for edge in (3/1.093, 90/.907, 99.03, 93.35):
            self.assertTrue(possible(edge))
        for value in (2., 100., 112.88):
            self.assertFalse(possible(value))
        for value in (None, True, float("nan"), 0):
            with self.assertRaises(ValueError):
                possible(value)

    def test_no_five(self):
        self.assertFalse(prefix(self.codes, dict.fromkeys(self.codes[-4:], True), {})["enough"])
        self.assertEqual(prefix(self.codes, dict.fromkeys(self.codes[-4:], True), {})["unique_order"], [])

    def test_outside_and_missing_log(self):
        code = self.codes[-1]
        self.s["snapshot"][code].update(amount=110000., outside=True)
        self.assertEqual(inspect(self.s)["unique_order"], [])
        self.s["known_outside"] = [code]
        del self.s["snapshot"][code]
        r = inspect(self.s)
        self.assertEqual(r["outside"], [code])
        self.assertEqual(r["unique_order"], [])

    def test_absent_etf_or_prior(self):
        del self.s["snapshot"][ETF]
        with self.assertRaisesRegex(ValueError, "510300"):
            inspect(self.s)
        del self.s["prior"][self.codes[0]]
        with self.assertRaisesRegex(ValueError, "历史"):
            inspect(self.s)

    def test_bad_stamp_or_ref(self):
        self.s["verified_refs"] = {self.codes[0]: 10.}
        with self.assertRaisesRegex(ValueError, "缺失"):
            inspect(self.s)
        self.s["captured"] = self.s["captured"].replace("10:02", "10:05")
        with self.assertRaisesRegex(ValueError, "越窗"):
            inspect(self.s)

    def test_no_trigger(self):
        self.s["snapshot"][ETF].update(close=10., low=9.99, high=10.01, amount=100000.)
        r = inspect(self.s)
        self.assertEqual(r["trigger_if_reviewable"], "cash")
        self.assertFalse(r["unique_order"])

    def test_command_read_only(self):
        script = Path(__file__).with_name("rank_gap292.py").resolve()
        with TemporaryDirectory() as f:
            p = Path(f)/"partial.json"
            del self.s["snapshot"][self.codes[0]]
            blob = json.dumps(self.s).encode()
            p.write_bytes(blob)
            cmd = [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(script), str(p)]
            r = json.loads(subprocess.check_output(cmd, cwd=f))
            self.assertEqual(r["unresolved"], self.codes[:1])
            self.assertEqual(p.read_bytes(), blob)
            self.assertEqual(list(p.parent.iterdir()), [p])
            p.write_bytes(b'{"day":"20220104","day":"20220104"}')
            self.assertNotEqual(subprocess.run(cmd, cwd=f, capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
