# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_bundle311.py
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from paper_bundle311 import amount, build, filename, publish, replace, strategy, tag
from smoke_bundle311 import proof


class BundleTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(amount("030000"), amount("30000.00"))
        self.assertEqual(amount("26527.59"), 2652759)
        self.assertNotEqual(tag(2652759), tag(2652760))
        self.assertNotEqual(tag(5000000), "Impulse302")
        self.assertNotEqual(tag(1), tag(100))

    def test_only_plain_values(self):
        for x in ("0", "0.009", "10.123", "-1", "nan", "5E3", "3/4", "3\n", "../1", "2+3"):
            with self.assertRaises(argparse.ArgumentTypeError):
                amount(x)
        for x in (False, 1.5, -1):
            with self.assertRaises(ValueError):
                tag(x)

    def test_param_replacement(self):
        code = strategy(2652759)
        self.assertIn("INITIAL_CASH = 26527.59\n", code)
        self.assertIn('NAME = "Impulse302_2652759fen"', code)
        self.assertIn('MODE = "PAPER"', code)
        self.assertIn(filename(2652759)+".md", code)
        self.assertIn("起始 26527.59 元", code)
        self.assertNotIn("passorder(", code)

    def test_repeated_template(self):
        with self.assertRaises(ValueError):
            replace("cash cash", "cash", "new")
        with self.assertRaises(ValueError):
            replace("", "cash", "new")

    def test_archive(self):
        cents = 2652759
        raw = build(cents)
        self.assertEqual(raw, build(cents))
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(len(z.namelist()), 5)
            self.assertIsNone(z.testzip())
            note = z.read(filename(cents)+".md").decode()
            self.assertIn("26527.59元", note)
            self.assertNotIn("按5万元空仓开始", note)
            for item in ("Review311.pyz", "Refill311.pyz"):
                with ZipFile(BytesIO(z.read(item))) as app:
                    self.assertIn(b'["capital"] == 26527.59', app.read("paper_clock289.py"))
                    self.assertIn(b'["initial"] == 26527.59', app.read("paper_clock289.py"))
                    self.assertIn(b'if old else 26527.59', app.read("paper_review296.py"))
                    self.assertIn(tag(cents).encode(), app.read("__main__.py"))

    def test_no_replace(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = publish(root, 1234)
            self.assertEqual(publish(root, 1234), path)
            path.write_bytes(b"prior")
            with self.assertRaises(ValueError):
                publish(root, 1234)
            self.assertEqual(path.read_bytes(), b"prior")

    def test_synthetic_30000(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/filename(3000000)
            raw = strategy(3000000).encode()
            path.write_bytes(raw)
            result = proof(str(path), sha256(raw).hexdigest())
            self.assertEqual([r["origin"] for r in result], ["ten", "mixed"])
            for r in result:
                self.assertAlmostEqual(r["cash"], 4911.962)


if __name__ == "__main__":
    unittest.main()
