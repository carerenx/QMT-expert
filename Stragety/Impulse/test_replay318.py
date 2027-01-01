# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_replay318.py
import csv
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np

import bundle_replay318 as kit
import inputs318 as inp
import replay318 as app


class OfflineInputs(unittest.TestCase):
    def test_calendar_and_manifest(self):
        with inp.INDEX.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["filename"] for r in rows], inp.entries())
        self.assertEqual(len(rows), 107)
        self.assertEqual(len({r["sha256"] for r in rows}), 107)
        self.assertEqual(int(rows[0]["bytes"]), 9*1437)
        for row in rows[1:]:
            self.assertEqual(int(row["bytes"]), (6*241+3)*1437*8)

    def test_same_size_replacement(self):
        with ZipFile(BytesIO(), "w") as archive:
            archive.writestr("sample", b"1235")
            with self.assertRaisesRegex(ValueError, "校验失败"):
                inp.checked(archive, inp.record("sample", b"1234"))

    def test_archive_extra_or_truncated(self):
        with ZipFile(BytesIO(), "w") as archive:
            archive.writestr("days.txt", b"20270101\n")
            rows = [dict(filename="days.txt")]
            with patch.object(inp, "entries", return_value=["days.txt"]):
                with self.assertRaisesRegex(ValueError, "大小变化"):
                    inp.verify_index(archive, rows)
                archive.writestr("prior_trade.csv", b"")
                with self.assertRaisesRegex(ValueError, "清单变化"):
                    inp.verify_index(archive, rows)

    def test_quality_rejections(self):
        with patch.object(inp, "COUNT", 2):
            valid = np.ones((2, inp.WIDTH))
            valid[:, -1] = 0
            self.assertEqual(inp.validate("600000", valid).shape, (2, 241, 6))
            for k, value in ((0, 1.5), (2, 0.), (4, -1.), (5, np.nan), (-3, 1.01), (-2, 0.6)):
                bad = valid.copy()
                bad[1, k] = value
                with self.assertRaises(ValueError):
                    inp.validate("600000", bad)
            valid[1, -1] = .08
            valid[1, -3] = .9
            inp.validate("600000", valid)
            with self.assertRaisesRegex(ValueError, "权益不符"):
                inp.validate("510300", valid)

    def test_code_whitelist(self):
        files = kit.content()
        self.assertIn("Stragety/Impulse/replay318.py", files)
        tables = {Path(p).name for p in files if p.endswith(".csv")}
        self.assertEqual(tables, {"V315_checked.csv", "V315_summary.csv", "V318_inputs.csv",
                                  "V318_files.csv", "original105.csv"})
        self.assertFalse(any(path.startswith("output/") for path in files))

    def test_ledger_review_does_not_accept_changed_input(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            path = home / "day.json"
            path.write_bytes(json.dumps({"cash": 30000}).encode())
            prior = app.fingerprint(home)
            path.write_bytes(json.dumps({"cash": 30001}).encode())
            self.assertNotEqual(app.fingerprint(home), prior)

    def test_all_scenarios_required(self):
        with (inp.HERE / "V315_checked.csv").open(encoding="utf8") as stream:
            rows = [r for r in csv.DictReader(stream) if r["arm"] == "both"]
        app.verify_summaries(rows, "checked")
        with self.assertRaises(AssertionError):
            app.verify_summaries(rows[:-1], "checked")
        rows[0]["fills"] = str(int(rows[0]["fills"]) + 1)
        with self.assertRaises(AssertionError):
            app.verify_summaries(rows, "checked")


if __name__ == "__main__":
    unittest.main()
