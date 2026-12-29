"""Offline tests for the independent pre-open sheet."""
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import check_preopen255 as study
import snapshot255 as capture


class TestPreopen(unittest.TestCase):
    def test_preopen_boundaries(self):
        self.assertTrue(capture.inside(capture.START))
        self.assertFalse(capture.inside(capture.END))
        self.assertFalse(capture.inside((datetime.fromisoformat(capture.START)-timedelta(microseconds=1)).isoformat()))
        self.assertFalse(capture.inside("2026-12-29T00:58:01+00:00"))
        self.assertFalse(capture.inside("2026-12-30T08:58:01+08:00"))

    def test_no_download_outside_window(self):
        with patch.object(capture, "now", return_value=capture.END), patch.object(capture.urllib.request, "urlopen") as url:
            with self.assertRaises(ValueError):
                capture.run(True)
            url.assert_not_called()

    def test_price_boundaries_independent_grid(self):
        for ref in [2.74, 2.76, 3, 10., 40., 89.99, 90., 90.84, 99.22, 99.24, 100., 495.3]:
            cents = int(round(ref * 100))
            allowed = [tick for tick in range(301, 9000) if abs(tick-cents) * 1000 < 93 * cents]
            expected = (allowed[0], allowed[-1]) if allowed else None
            self.assertEqual(study.interval(ref), expected)
        self.assertEqual(study.interval(10), (908, 1092))
        self.assertEqual(study.interval(90.84)[1], 8999)
        self.assertIsNone(study.interval(175.52))

    def test_source_date_required(self):
        capture.validate("000001_cross.json", b'[{"day":"2026-12-28"}]')
        with self.assertRaises(ValueError):
            capture.validate("000001_cross.json", b'[{"day":"2026-12-25"}]')
        with self.assertRaises(ValueError):
            capture.validate("510300_minute.json", b'{"code":0,"data":{"sh510300":{"data":[]}}}')

    def test_no_overwrite_or_changed_table(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)
            inputs = (dict(day=study.TODAY), [dict(code="000001")])
            with patch.object(study, "OUT", out), patch.object(study, "build", return_value=inputs), \
                    patch.object(study, "now", return_value="2026-12-29T09:00:00+08:00"), \
                    patch.object(study, "manifest", return_value=b'[{"end":"2026-12-29T08:58:20+08:00"}]'):
                self.assertEqual(study.verify_or_seal(True), inputs)
                self.assertEqual(study.verify_or_seal(), inputs)
                with self.assertRaises(ValueError):
                    study.verify_or_seal(True)
                (out / "queue.csv").write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    study.verify_or_seal()

    def test_thresholds_depend_on_reference(self):
        prior = dict(close=[[1.]]*20, reference=[[1.]]*20)
        charge = study.limits(prior)
        self.assertEqual(charge, (Fraction(96, 100), Fraction(1025, 1000)))
        self.assertNotEqual(Fraction("3.971") * charge[0], Fraction("3.972") * charge[0])


if __name__ == "__main__":
    unittest.main()
