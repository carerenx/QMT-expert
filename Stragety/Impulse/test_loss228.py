"""Independent missing receipt and sales fixture, no network or account."""
from types import SimpleNamespace
import unittest
from missing_receipt_core import snapshot


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.day = "2025-07-01"
        self.key = "40/600001"
        self.initial = dict(day=self.day,cash=5000.,positions={"600001":300},sellable={"600001":300})
        self.state = dict(day=self.day,orders={self.key:{}},cash=5994.,positions={"600001":200},sellable={"600001":200})
        self.trades = {(self.day,self.key):[
            SimpleNamespace(qty=-100,price=10.,fee=6.,minute=40,detail=42,code="600001"),
            SimpleNamespace(qty=-100,price=10.,fee=1.,minute=41,detail=43,code="600001")]}

    def test_drop_later_leg(self):
        msg = [self.key,"trade",100,self.key+"/41",10.,1.]
        current,final,omitted = snapshot(self.initial,self.state,self.trades,42,52,msg)
        self.assertEqual(current["cash"],5994.)
        self.assertEqual(final["cash"],6993.)
        self.assertEqual(final["positions"],{"600001":100})
        self.assertEqual(len(omitted),1)
        self.assertEqual(self.initial["cash"],5000.)

    def test_report_absence_not_assumed(self):
        msg = [self.key,"trade",100,self.key+"/42",10.,1.]
        with self.assertRaises(AssertionError):
            snapshot(self.initial,self.state,self.trades,42,52,msg)

    def test_earlier_detail_already_in_state(self):
        old = dict(self.initial,cash=5994.,positions={"600001":200},sellable={"600001":200})
        state = dict(self.state,cash=6993.,positions={"600001":100},sellable={"600001":100})
        current,final,omitted = snapshot(old,state,self.trades,43,52,[self.key,"canceled",200])
        self.assertEqual(current,final)
        self.assertEqual(final["cash"],6993.)
        self.assertFalse(omitted)


if __name__=="__main__":
    unittest.main()
