# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_morning277.py. Local fixtures only."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_morning277 as audit


class TestMorning(unittest.TestCase):
    def test_empty_malformed_and_changed_are_distinct(self):
        for body, expected in [(b"", "empty"), (b" ", "malformed"), (b"{", "malformed"), (b"{}", "parsed")]:
            digest = sha256(body).hexdigest()
            self.assertEqual(audit.inspect_body(body, digest)[0], expected)
            with self.assertRaisesRegex(ValueError, "changed"):
                audit.inspect_body(body+b"x", digest)

    def test_source_time_before_request(self):
        item = audit.clocks("2026-12-30T10:10:03.125+08:00", "2026-12-30T10:10:03.325+08:00", "10:09:59")
        self.assertTrue(item["prior"])
        self.assertFalse(item["crossed"])
        self.assertEqual(item["before_s"], 4.125)
        self.assertEqual(item["request_ms"], 200)

    def test_network_crossing_is_separate(self):
        item = audit.clocks("2026-12-30T10:09:59.925+08:00", "2026-12-30T10:10:00.050+08:00", "10:09:59")
        self.assertTrue(item["crossed"])
        self.assertFalse(item["prior"])

    def test_invalid_clock_fails(self):
        for tag in ("10:10:04", "10:11:04"):
            with self.assertRaises(ValueError):
                audit.clocks("2026-12-30T10:10:03+08:00", "2026-12-30T10:10:03.1+08:00", tag)
        with self.assertRaises(ValueError):
            audit.clocks("2026-12-30T10:10:03+08:00", "2026-12-30T10:10:02+08:00", "10:10:01")

    def test_earlier_label_does_not_imply_agreement(self):
        point = dict(label="1000", close=10, reference=10, volume=2000, turnover=20000)
        unchanged = audit.compare_ten(point, point, point, 11)
        self.assertTrue(unchanged["second_diff"])
        self.assertFalse(unchanged["close_changed"])
        revised = audit.compare_ten(point, dict(point, turnover=20010), point, None)
        self.assertTrue(revised["turnover_changed"])
        self.assertFalse(revised["five_available"])
        with self.assertRaises(ValueError):
            audit.compare_ten(point, dict(point, label="1009"), point, 10)

    def test_seal_does_not_replace_identity_or_coverage(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            at = "2026-12-30T10:02:04+08:00"
            head = json.dumps(dict(day=audit.c.DAY, kind="morning", usage="archive_only",
                                   reason="missed", started=at)).encode()
            window = dict(started=at, finished="2026-12-30T10:02:15+08:00")
            (path/"archive.json").write_bytes(head)
            name = "600660_five.json"
            row = dict(name=name, url=audit.c.archive125.jobs("morning")[name], start=at, end=at,
                       sha256=sha256(b"").hexdigest())
            (path/name).write_bytes(b"")
            line = json.dumps(row).encode()+b"\n"
            for data, error in [(line, "scope"), (line*2, "request")]:
                (path/"requests.jsonl").write_bytes(data)
                seal = sha256(head+data).hexdigest()
                (path/"seal.txt").write_text(seal)
                with patch.dict(audit.SEALS, morning=seal):
                    with self.assertRaisesRegex(ValueError, error):
                        audit.morning_files(path, window)
                    (path/name).write_bytes(b"[]")
                    with self.assertRaisesRegex(ValueError, "response changed"):
                        audit.morning_files(path, window)
                    (path/name).write_bytes(b"")
