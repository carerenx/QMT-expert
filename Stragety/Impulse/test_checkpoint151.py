# 离线故障测试 python Stragety/Impulse/test_checkpoint151.py。临时SQLite与模拟回报，见 V151.md。
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from budget_checkpoint import pin_budget
from observation_core import VERSION
from order_guard import start,prepare
from order_journal import initialize,apply


DAYS = ["2026-07-31","2026-08-03","2026-08-04","2026-08-05"]
CODES = ["510300","600001","600002","600003","600004","600005","600006"]
TARGETS = CODES[1:6]


def quotes():
    return {c:dict(day=DAYS[1],code=c,close=price,reference=price,volume=10000,minute=39)
            for c,price in zip(TARGETS,[45.,10.,10.,10.,10.],strict=True)}


class Checkpoint(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"模拟.db"
        initialize(self.path,calendar=DAYS,universe=CODES,budget_policy="lots",day=DAYS[0],
                   cash=30000.,positions={},targets=[],stress=True)
        self.empty = dict(cash=30000.,positions={},sellable={},open_keys=[])
        self.signal = dict(version=VERSION,date=DAYS[1],codes=CODES,mode="dip",remaining=11,targets=TARGETS)
        apply(self.path,DAYS[0],"seal",**self.empty)
        apply(self.path,DAYS[0],"roll",signal=self.signal,account=dict(day=DAYS[1],**self.empty),actions={})
        self.data = dict(minute=41,quotes=quotes())
        self.intent = dict(key="k",code=TARGETS[0],side=1,qty=100,limit=45.1)

    def call(self,command,**data):
        return apply(self.path,DAYS[1],command,**data)

    def test_no_equal_slot_fallback(self):
        with self.assertRaisesRegex(ValueError,"need budget snapshot"):
            self.call("intent",**self.intent)
        self.assertIsNone(self.call("inspect")["state"]["budget"])

    def test_duplicate_after_partial_does_not_restore_budget(self):
        pinned = self.call("budget",**self.data)
        self.assertTrue(pinned["created"])
        allocation = pinned["state"]["budget"]
        self.assertGreater(allocation[TARGETS[0]],4500)
        self.assertLessEqual(sum(allocation.values()),15000.0001)
        order = dict(self.intent,key="pair",code=TARGETS[1],qty=200,limit=10.01)
        self.assertTrue(self.call("intent",**order)["created"])
        self.assertFalse(self.call("intent",**order)["created"])
        report = dict(key="pair",kind="trade",trade_id="p1",qty=100,price=10.,fee=7.)
        self.call("report",**report)
        self.call("report",**report)
        repeated = self.call("budget",**self.data)
        self.assertFalse(repeated["created"])
        self.assertEqual(repeated["unsettled"],["pair"])
        self.assertAlmostEqual(repeated["state"]["budget"][TARGETS[1]],allocation[TARGETS[1]]-1007)
        self.call("report",key="pair",kind="filled",qty=200)
        self.assertEqual(self.call("inspect")["unsettled"],["pair"])
        self.call("report",**dict(report,trade_id="p2",fee=2.))
        self.assertEqual(self.call("inspect")["unsettled"],[])
        self.assertEqual(self.call("inspect")["state"]["cash"],27991.)

    def test_conflict_halts_without_reset(self):
        pinned = self.call("budget",**self.data)
        changed = deepcopy(self.data)
        changed["quotes"][TARGETS[0]]["close"] += .01
        with self.assertRaisesRegex(ValueError,"conflicting"):
            self.call("budget",**changed)
        state = self.call("inspect")["state"]
        self.assertTrue(state["halt"])
        self.assertEqual(state["budget"],pinned["state"]["budget"])
        with self.assertRaises(ValueError):
            self.call("intent",**self.intent)

    def test_stale_quote(self):
        self.data["quotes"][TARGETS[0]]["minute"] -= 1
        with self.assertRaisesRegex(ValueError,"stale"):
            self.call("budget",**self.data)
        self.assertTrue(self.call("inspect")["state"]["halt"])

    def test_pending_sale_prevents_lock(self):
        state = start(DAYS[1],30000.,{CODES[-1]:100},TARGETS,True)
        state.update(mode="dip",sealed=False,budget_policy="lots")
        prepare(state,"sell",CODES[-1],-1,100,10.)
        with self.assertRaisesRegex(ValueError,"sale incomplete"):
            pin_budget(state,CODES,"first",minute=60,quotes=quotes())

    def test_cannot_change_mid_hold(self):
        self.call("seal",**self.empty)
        bad = dict(self.signal,date=DAYS[2],targets=[],mode="cash",remaining=0)
        with self.assertRaisesRegex(ValueError,"holding period"):
            self.call("roll",signal=bad,account=dict(day=DAYS[2],**self.empty),actions={})
        self.assertTrue(self.call("inspect")["state"]["halt"])

    def test_interrupted_write_rolls_back(self):
        program = """
import json
import os
import sys
import order_journal

def stop_before_commit(db,command,state):
    saved(db,command,state)
    os._exit(71)

saved = order_journal.append
order_journal.append = stop_before_commit
order_journal.apply(sys.argv[1],sys.argv[2],"budget",**json.loads(sys.argv[3]))
"""
        result = subprocess.run([sys.executable,"-c",program,str(self.path),DAYS[1],json.dumps(self.data)],
                                cwd=Path(__file__).parent,timeout=30,capture_output=True,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual(result.returncode,71,result.stderr)
        current = self.call("inspect")["state"]
        self.assertIsNone(current["budget"])
        self.assertNotIn("budget_stamp",current)
        self.assertTrue(self.call("budget",**self.data)["created"])

    def test_partial_cancellation_waits_for_details(self):
        self.call("budget",**self.data)
        code = TARGETS[1]
        item = dict(self.intent,key="s",code=code,qty=200,limit=10.)
        self.call("intent",**item)
        self.call("report",key="s",kind="cancel_requested")
        self.call("report",key="s",kind="canceled",qty=100)
        self.assertEqual(self.call("inspect")["unsettled"],["s"])
        with self.assertRaisesRegex(ValueError,"unsettled order"):
            self.call("intent",**dict(item,key="s2",qty=100))
        self.call("report",key="s",kind="trade",trade_id="late",qty=100,price=10.,fee=7.)
        state = self.call("inspect")["state"]
        self.assertEqual(state["positions"],{code:100})
        self.assertAlmostEqual(state["budget"][code],state["initial_budget"][code]-1007.)
        self.assertTrue(self.call("intent",**dict(item,key="s2",qty=100))["created"])

    def test_reject_excess_after_lock(self):
        self.call("budget",**self.data)
        with self.assertRaisesRegex(ValueError,"cash or slot"):
            self.call("intent",**dict(self.intent,qty=200))
        self.assertEqual(self.call("inspect")["state"]["orders"],{})

    def test_new_day_requires_new_snapshot(self):
        self.call("budget",**self.data)
        self.call("seal",**self.empty)
        sig = dict(self.signal,date=DAYS[2],remaining=10)
        state = self.call("roll",signal=sig,account=dict(day=DAYS[2],**self.empty),actions={})["state"]
        self.assertIsNone(state["budget"])
        self.assertNotIn("budget_stamp",state)
        self.assertEqual(state["budget_policy"],"lots")


if __name__=="__main__":
    unittest.main()
