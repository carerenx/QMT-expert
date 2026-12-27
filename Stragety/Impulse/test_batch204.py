"""Synthetic safety and sizing checks for first batch replay."""
from copy import deepcopy
import unittest
from first_batch_core import build,reconcile
from order_guard import start,prepare

DAY = "2026-12-24"
CODES = ["600001","600002","600003","600004","600005"]


class Batch(unittest.TestCase):
    def setUp(self):
        self.state = start(DAY,50000.,{},CODES,True)
        self.state.update(mode="jump",initial_budget=dict.fromkeys(CODES,10000.))
        self.row = dict(label="1009",close="10.00",volume=20000,reference="10.00")
        self.tape = {c:self.row.copy() for c in CODES}
        self.requests = [(f"41/{c}",c,1,200,10.10) for c in CODES]
        for entry in self.requests:
            prepare(self.state,*entry)

    def test_clock(self):
        self.assertEqual(build(DAY,CODES[0],self.row,39)["minute"],39)
        with self.assertRaises(ValueError):
            build(DAY,CODES[0],self.row,38)
        with self.assertRaises(ValueError):
            build(DAY,CODES[0],dict(self.row,volume=-1),39)

    def test_limits(self):
        rows = reconcile(self.requests,self.state,self.tape)
        self.assertEqual([r["affordable"] for r in rows],[900]*5)
        self.assertEqual([r["qty"] for r in rows],[200]*5)
        self.tape[CODES[0]]["volume"] = 19900
        with self.assertRaisesRegex(ValueError,"disagreement"):
            reconcile(self.requests,self.state,self.tape)

    def test_inconsistent(self):
        for key,value in (("halt","halt"),("mode","dip"),("fills",{"key":True})):
            with self.assertRaises(ValueError):
                reconcile(self.requests,dict(self.state,**{key:value}),self.tape)
        tampered = deepcopy(self.state)
        tampered["orders"][self.requests[0][0]]["limit"] = 9.9
        with self.assertRaisesRegex(ValueError,"cash reserve"):
            reconcile(self.requests,tampered,self.tape)
