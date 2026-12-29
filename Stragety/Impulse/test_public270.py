# -*- coding: utf-8 -*-
"""python -m unittest discover -s Stragety/Impulse -p test_public270.py. Synthetic payloads only."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check_public270 import report
from check_qmt253 import strategy
from public_book_core import decode, depth, evaluate, read_one
from quotes94 import sources


DAY = "2026-12-28"
CODE = "600050"
SYMBOL = "sh"+CODE


def fixture():
    tag = [""] * 37
    tag[2:7] = [CODE, "10.00", "10.00", "10.00", "6200"]
    for i in range(5):
        tag[9+2*i:11+2*i] = [str((999-i)/100), str(1+i)]
        tag[19+2*i:21+2*i] = [str((1001+i)/100), str(i+1)]
    tag[30] = "20261228100901"
    tag[35:37] = ["10.00/6200/6200000", "6200"]
    rows = []
    for n in range(39):
        clock = 570+n
        rows.append("%02d%02d 10.00 %d %d" % (clock//60, clock%60, n*100, n*100000))
    session = dict(prec="10.00", date="20261228", data=rows)
    return dict(code=0, data={SYMBOL: dict(data=[session], qt={SYMBOL: tag})})


class PublicBooks(unittest.TestCase):
    def setUp(self):
        self.q = strategy()
        self.doc = fixture()
        self.raw = self.doc["data"][SYMBOL]["qt"][SYMBOL]
        self.end = datetime(2026, 12, 28, 10, 9, 3)

    def evaluate(self):
        return evaluate(self.q, self.doc, CODE, DAY, 1008, self.end)

    def test_side_and_depth(self):
        result = self.evaluate()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["sell_limit"], 990)
        self.assertEqual(result["buy_limit"], 1010)
        self.assertEqual(result["lots"], 1)
        tick = decode(self.doc, CODE, DAY, 1008)[1]
        self.assertEqual(depth(tick, -1, 998), 3)
        self.assertEqual(depth(tick, 1, 1003), 6)
        self.assertEqual(depth(tick, 1, 1000), 0)

    def test_no_offer(self):
        self.raw[19:29] = ["0"]*10
        result = self.evaluate()
        self.assertEqual(result["buy_top"], 0)
        self.assertEqual(result["buy_depth"], 0)
        self.assertEqual(result["buy_enough"], 0)
        self.assertEqual(result["sell_depth"], 15)

    def test_crossing_minutes_and_future(self):
        rows = [self.evaluate()]
        for tag, expected in [("20261228100859", "prior"), ("20261228100904", "future")]:
            self.raw[30] = tag
            r = self.evaluate()
            self.assertEqual(r["status"], expected)
            self.assertNotIn("buy_margin", r)
            rows.append(r)
        total = report(rows)
        self.assertEqual(total["same"], 1)
        self.assertEqual(total["buy_enough"], 1)

    def test_reject_inconsistent_fields(self):
        for n, value in [(2, "600001"), (4, "9.99"), (11, "10"), (19, "9.99"), (20, "0"),
                         (21, "10.01"), (30, "20261227100901"), (35, "10/5/10"), (36, "0")]:
            old = self.raw[n]
            self.raw[n] = value
            with self.assertRaises((ValueError, RuntimeError)):
                self.evaluate()
            self.raw[n] = old

    def test_older_total_than_minute(self):
        self.raw[6] = "3799"
        self.raw[36] = "3799"
        self.raw[35] = "10.00/3799/3799000"
        with self.assertRaisesRegex((ValueError, RuntimeError), "behind"):
            self.evaluate()

    def test_capacity_zero_excluded(self):
        rows = self.doc["data"][SYMBOL]["data"][0]["data"]
        rows[-1] = "1008 10.00 3799 3799000"
        result = self.evaluate()
        self.assertEqual(result["lots"], 0)
        self.assertEqual(result["buy_enough"], 0)

    def test_changed_manifest_and_bad_quote_separate(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder/(CODE+".json")
            self.raw[30] = ""
            path.write_bytes(json.dumps(self.doc).encode())
            row = dict(start=DAY+"T10:09:02+08:00", end=DAY+"T10:09:03+08:00", code=CODE,
                       url=sources(CODE)["minute"], sha256=sha256(path.read_bytes()).hexdigest())
            args = (self.q, folder, row, CODE, DAY, 1009, 1008, ".json")
            self.assertEqual(read_one(*args)["status"], "invalid")
            path.write_bytes(b"{}")
            with self.assertRaisesRegex((ValueError, RuntimeError), "changed"):
                read_one(*args)
