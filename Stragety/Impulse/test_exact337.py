# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_exact337.py
# 见V337.md。标准库模拟包、分数手数、首批状态、同名防覆盖及四个等号反例。
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from bundle_round312 import build, filename
from edges337 import for_cash, models
from exact337 import audit_first, exact_first, package, publish


class FirstLots(TestCase):
    def test_four_boundaries(self):
        cases = [([2801, 655, 5053, 4427, 1662], 4922467, False, 1, 1500),
                 ([2801, 655, 5053, 4427, 1662], 3288253, True, 1, 1000),
                 ([2055, 1454, 1655, 3181, 1611], 5147809, False, 0, 500),
                 ([5259, 4493, 3280, 5274, 1525], 3057136, False, 4, 400)]
        for prices, cash, joint, target, qty in cases:
            limits = dict(enumerate(prices))
            for offset in (-1, 0, 1):
                args = (cash+offset, limits, True, False, joint)
                self.assertEqual(exact_first(*args), audit_first(*args))
                self.assertEqual(exact_first(*args)[target], qty-(100 if offset < 0 else 0))

    def test_arithmetic(self):
        random = Random(337)
        for k in range(300):
            prices = {j: random.randrange(1, 12001) for j in range(5)}
            args = (random.randrange(1, 20000000), prices, bool(k&1), bool(k&2), bool(k&4))
            self.assertEqual(exact_first(*args), audit_first(*args))

    def test_nonpositive(self):
        prices = dict.fromkeys(range(5), 1000)
        self.assertEqual(exact_first(1, prices, True, True), dict.fromkeys(range(5), 0))

    def test_same_or_conflict(self):
        cents = 3000000
        original = build(cents)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            target = publish(folder, cents)
            self.assertEqual(target, publish(folder, cents))
            self.assertNotEqual(target.read_bytes(), original)
            self.assertEqual(build(cents), original)
            with ZipFile(BytesIO(package(cents))) as archive:
                code = archive.read(filename(cents)+".py")
                self.assertIn(b'NAME = "Impulse312Exact_"', code)
                self.assertIn(sha256(code).hexdigest().encode(), archive.read("SHA256.txt"))
                self.assertIn(b'MODE = "PAPER"', code)
            target.write_bytes(b"archive")
            with self.assertRaises(ValueError):
                publish(folder, cents)
            self.assertEqual(target.read_bytes(), b"archive")

    def test_capacity(self):
        q = models()[0]
        quotes = {str(k): dict(close=10., ref=10., volume=9999, outside=False) for k in range(5)}
        result = for_cash(q, "20260109", "jump", quotes, 5000000)
        self.assertEqual(set(result.values()), {0})
        quotes["1"]["volume"] = 10000
        self.assertEqual(for_cash(q, "20260109", "jump", quotes, 5000000)["1"], 100)

    def test_wrong_cash(self):
        engine = models()[0]
        quotes = {str(k): dict(close=10., ref=10., volume=20000, outside=False) for k in range(5)}
        s = dict(day="20260109", exposure=1., targets=list(quotes), opening={}, positions={}, orders={},
                 refill=False, exhausted=[], halt=False, last=40, phase="hold", clock=dict(first="20260109"),
                 refs={c: 10. for c in quotes})
        with self.assertRaisesRegex((ValueError, RuntimeError), "首批本金"):
            engine.propose(s, 41, quotes, engine.INITIAL_CASH+.01, {})
