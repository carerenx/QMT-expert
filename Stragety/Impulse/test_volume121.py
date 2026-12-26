"""Offline tests. python Stragety/Impulse/test_volume121.py"""
import unittest
from Impulse_v121_volume import inspect_volume,change


class VolumeChecks(unittest.TestCase):
    def setUp(self):
        self.rows = [f"{i:04} 10 100 100000" for i in range(930,960)]
        self.rows.extend(["1000 10 120 120000","1001","1002"])
        record = dict(date="20261222",prec=10,data=self.rows)
        self.minute = dict(code=0,data=dict(sh600000=dict(data=[record])))
        self.five = [dict(day="2026-12-22 10:00:00",volume=3000,low="9.9",high="10.1",close="10")]

    def check(self):
        return inspect_volume("600000","2026-12-22",self.minute,self.five)

    def test_stale(self):
        self.assertEqual(self.check(),"pass")
        change(self.rows,"both")
        self.assertEqual(self.check(),"zero_review")

    def test_amount(self):
        change(self.rows,"amount")
        self.assertEqual(self.check(),"amount_review")

    def test_double(self):
        change(self.rows,"double")
        self.assertEqual(self.check(),"amount_review")

    def test_coherent_corruption_is_unresolved(self):
        self.rows[30] = "1000 10 110 110000"
        self.assertEqual(self.check(),"pass")

    def test_reverse(self):
        self.rows[30] = "1000 10 99 110000"
        with self.assertRaisesRegex(ValueError,"counter reversal"):
            self.check()
