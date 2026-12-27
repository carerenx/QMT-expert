# 离线合成核验 python Stragety/Impulse/test_archive183.py。无实盘入口，见V183.md。
from decimal import Decimal
import unittest

from archive_input_core import DAYS,archives,reviewed


class ArchivedInputs(unittest.TestCase):
    def test_source_labels(self):
        self.assertEqual([archives(d)[2] for d in DAYS],["forward98","forward107"]+["retrospective"]*3)
        with self.assertRaises(ValueError):
            archives("2026-12-28")

    def test_reviewed_day(self):
        reviewed("002475",DAYS[2],Decimal("48.75"),Decimal("48.69"))
        with self.assertRaises(ValueError):
            reviewed("002475",DAYS[2],Decimal("48.75"),Decimal("48.75"))

    def test_other_day_or_code(self):
        for code,day in (("002475",DAYS[3]),("600001",DAYS[2])):
            with self.assertRaises(ValueError):
                reviewed(code,day,Decimal("48.75"),Decimal("48.69"))

    def test_prior_changed(self):
        with self.assertRaises(ValueError):
            reviewed("002475",DAYS[2],Decimal("48.76"),Decimal("48.70"))


if __name__=="__main__":
    unittest.main()
