# 离线检查 python Stragety/Impulse/test_segment116.py。使用临时目录，无联网，见 V116.md。
import unittest
from unittest.mock import patch
import tempfile
from datetime import datetime
import Impulse_v116_segment as s


class Segment(unittest.TestCase):
    def test_gap(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,"OUT",s.Path(tmp)):
            (s.OUT/s.DAYS[0]/"close").mkdir(parents=True)
            with self.assertRaisesRegex(ValueError,"skipped"):
                s.run()

    def test_late(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,"OUT",s.Path(tmp)), patch.object(
                s,"now",return_value=datetime.fromisoformat("2026-12-29T10:02:10+08:00")):
            with self.assertRaisesRegex(ValueError,"scheduled session"):
                s.run(True)
            self.assertFalse(list(s.OUT.iterdir()))

    def test_archive(self):
        with patch.object(s,"archive_manifest",return_value=b"modified"):
            with self.assertRaisesRegex(ValueError,"archive changed"):
                s.run()


if __name__=="__main__":
    unittest.main()
