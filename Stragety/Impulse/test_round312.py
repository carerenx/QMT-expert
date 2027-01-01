# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_round312.py
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from bundle_round312 import build, filename, publish, strategy, tag
from review_round312 import review
from smoke_round312 import fixtures, following, simulate


class SingleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.cash = 3000000
        self.folder = self.home/tag(self.cash)/"PAPER"
        path = self.home/(filename(self.cash)+".py")
        raw = strategy(self.cash).encode()
        path.write_bytes(raw)
        self.base = fixtures(path, sha256(raw).hexdigest())

    def desk(self):
        return self.base.fixture.Demo(self.home)

    def test_settle_only_once(self):
        desk = self.desk()
        for day in range(4):
            if day:
                following(desk)
            s = simulate(desk)
            result = review(self.folder, self.cash)
            self.assertEqual(s["clock"]["potential"], "jump")
            self.assertEqual(result["settled"], day == 3)
            self.assertEqual(result["net"] is None, day < 3)
            self.assertEqual(s["phase"], "hold" if day < 3 else "exit")
            self.assertEqual(s["left"], max(0, 2-day))
            self.assertEqual(result["entered"]["day"], "20260330")
            self.assertTrue(all(o["side"] == (1 if not day else -1) for o in s["orders"].values()))
        self.assertEqual(result["orders"], 10)
        self.assertAlmostEqual(result["net"], -188.4875)
        following(desk)
        desk.pulse(33)
        self.assertFalse((self.folder/(desk.day+".json")).exists())
        self.assertEqual(review(self.folder, self.cash), result)

    def test_ambiguous_wait_no_buy(self):
        desk = self.desk()
        desk.q.daily_bounds = lambda df: None
        s = simulate(desk)
        self.assertEqual(s["clock"]["potential"], "jump")
        self.assertFalse(s["clock"]["qualified"])
        self.assertEqual(s["phase"], "wait")
        self.assertFalse(s["orders"] or s["positions"] or s["targets"] or s["settled"])
        self.assertEqual(s["cash"], 30000)
        self.assertEqual(review(self.folder, self.cash)["waiting"], 1)

    def test_no_direction_stays_armed(self):
        desk = self.desk()
        original = desk.get_market_data_ex
        def neutral(*args, **kwargs):
            data = original(*args, **kwargs)
            if desk.t == 33 and kwargs["period"] == "1m" and "510300.SH" in data:
                data["510300.SH"].iloc[0].update(close=10., low=9.99, high=10.01, amount=5000000.)
            return data
        desk.get_market_data_ex = neutral
        s = simulate(desk)
        self.assertEqual(s["phase"], "wait")
        self.assertFalse(s["settled"])
        desk.get_market_data_ex = original
        following(desk)
        entered = simulate(desk)
        self.assertEqual(entered["phase"], "hold")
        self.assertEqual(entered["clock"]["first"], desk.day)
        self.assertEqual(review(self.folder, self.cash)["waiting"], 1)

    def test_no_cash_still_waits_to_expiry(self):
        tiny = self.home/"one.py"
        tiny.write_bytes(strategy(1).encode())
        desk = fixtures(tiny, sha256(tiny.read_bytes()).hexdigest()).fixture.Demo(self.home)
        for day in range(4):
            if day:
                following(desk)
            s = simulate(desk)
            self.assertEqual(s["settled"], day == 3)
            self.assertFalse(s["orders"] or s["positions"])
        result = review(self.home/tag(1)/"PAPER", 1)
        self.assertEqual(result["net"], 0)

    def test_wait_locked_and_unpaid(self):
        q = self.desk().q
        s = dict(phase="exit", done=True, orders={}, positions={}, locks={}, due={}, halt="", missed=[])
        self.assertTrue(q.finished(s))
        for k, value in (("locks", {"000001": ["20260331", 20]}), ("due", {"20260331": 32.}),
                         ("positions", {"000001": 100}), ("orders", {"order": {"final": None, "filled": 0}}),
                         ("missed", [[40, 40]]), ("done", False), ("halt", "missing"), ("phase", "hold")):
            self.assertFalse(q.finished(dict(s, **{k: value})), k)

    def test_unverified_changes(self):
        desk = self.desk()
        s = simulate(desk)
        with self.assertRaises(ValueError):
            review(self.folder, 2999999)
        for field, edited in (("phase", "exit"), ("settled", True), ("left", 1), ("cash", s["cash"]+.01),
                              ("targets", []), ("capital", 30000.01), ("initial", 30000.01),
                              ("clock", dict(s["clock"], first=None))):
            path = self.folder/(s["day"]+".json")
            path.write_text(json.dumps(dict(s, **{field: edited})), encoding="utf8")
            with self.assertRaises(ValueError, msg=field):
                review(self.folder, self.cash)

    def test_packaging(self):
        path = publish(self.home, self.cash)
        self.assertEqual(path, publish(self.home, self.cash))
        self.assertEqual(path.read_bytes(), build(self.cash))
        self.assertNotEqual(tag(self.cash), tag(self.cash+1))
        with ZipFile(path) as outer:
            with ZipFile(BytesIO(outer.read("Review312.pyz"))) as inner:
                self.assertIn(b"CAPITAL_FEN = 3000000", inner.read("__main__.py"))
            self.assertEqual(outer.read(filename(self.cash)+".py"), strategy(self.cash).encode())
            self.assertIn(tag(self.cash), outer.read(filename(self.cash)+".md").decode())
        path.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            publish(self.home, self.cash)
        self.assertEqual(path.read_bytes(), b"existing")


if __name__ == "__main__":
    unittest.main()
