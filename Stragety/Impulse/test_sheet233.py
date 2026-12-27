"""Only synthetic review rows and temporary test material. No real observation saved."""
from copy import deepcopy
import unittest
from single_sheet_core import DAY,PLAN,SEED,evaluate,sheet
from test_queue200 import fake


class Observation(unittest.TestCase):
    def setUp(self):
        data = fake()[0]
        self.prior = data["prior"]
        self.names = {c:c for c in self.prior["codes"][1:]}
        self.rows = sheet(self.prior,self.names)
        self.queue = [t["code"] for t in sorted(self.rows,key=lambda t:t["dip"])]
        queues = {b:{k:dict(order=self.queue) for k in ("jump","dip")} for b in ("turnover","upper")}
        self.plan = dict(day=DAY,asof="2026-12-25",always=["510300"],queues=queues)
        self.report = dict(read_only=True,orders_allowed=False,seed=SEED,parent=PLAN,status="waiting",
                           history=[],next_day=DAY,next_stage="morning",pending=deepcopy(self.plan))

    def check(self):
        return evaluate(self.rows,self.plan,self.report)

    def test_first_list_uses_ten_only(self):
        changed = deepcopy(self.prior)
        changed["close"][14][-1] *= 1.05
        before = {t["code"]:t["start"] for t in self.rows}
        after = {t["code"]:t["start"] for t in sheet(changed,self.names)}
        self.assertEqual(before,after)
        changed["dates"][-1] = DAY
        with self.assertRaises(ValueError):
            sheet(changed,self.names)

    def test_pending_no_signal_and_wrong_parent(self):
        self.assertFalse(self.check()["signal_evaluated"])
        self.report["status"] = "not_captured"
        self.assertFalse(self.check()["signal_evaluated"])
        self.report["parent"] = ""
        with self.assertRaises(ValueError):
            self.check()

    def test_no_signal(self):
        obs = dict(day=DAY,mode="cash",targets=[],checks={},carried=False)
        self.report["history"] = [dict(day=DAY,prepared=self.plan,observed=obs)]
        self.assertEqual(self.check()["status"],"no_signal")
        self.assertFalse(self.check()["signal_evaluated"])
        obs["targets"] = self.queue[:5]
        with self.assertRaises(ValueError):
            self.check()

    def test_retain_outside_and_require_full_evidence(self):
        steps = [dict(code=c,rank=i,status="selected" if i>32 else "move")
                 for i,c in enumerate(self.queue[:37],1)]
        channels = {q+"_"+b:deepcopy(steps) for q in ("minute","five") for b in ("turnover","upper")}
        obs = dict(day=DAY,mode="dip",targets=self.queue[32:37],checks=channels,carried=False)
        self.report["history"] = [dict(day=DAY,prepared=self.plan,observed=obs)]
        result = self.check()
        self.assertEqual(result["targets_outside"],self.queue[35:37])
        self.assertEqual(result["prefix_outside"]["five_upper"],self.queue[35:37])
        self.assertFalse(result["orders_allowed"])
        channels["five_upper"][6]["code"] = self.queue[5]
        with self.assertRaises(ValueError):
            self.check()
        del channels["five_upper"]
        with self.assertRaises(ValueError):
            self.check()
