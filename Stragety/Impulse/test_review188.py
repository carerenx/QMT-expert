# 离线合成核验 python Stragety/Impulse/test_review188.py。无实盘入口，见V188.md。
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

from halt_review_core import inspect
from order_journal import apply
import test_paired177 as fixture

DAY = fixture.DAYS[1]


def receipt(*args):
    return dict(day=DAY,args=list(args))


class Review(unittest.TestCase):
    def setUp(self):
        self.case = fixture.PairedJournal()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.path = self.case.db
        self.case.roll(1)
        apply(self.path,DAY,"minute",**fixture.tick(1,40))
        sent = apply(self.path,DAY,"minute",**fixture.tick(1,41))["requests"]
        self.key = sent[0][0]
        self.code = sent[0][1]
        self.fill = (self.key,"trade",100,"part",10.,6.)
        self.rest = [receipt(self.key,"canceled",100)]+[receipt(x[0],"rejected",0) for x in sent[1:]]
        data = fixture.tick(1,42,[self.fill])
        data["quotes"][self.code]["reference"] = 9.1
        with self.assertRaisesRegex(ValueError,"minute reference conflict"):
            apply(self.path,DAY,"minute",**data)
        self.before = self.path.read_bytes()
        self.start = inspect(self.path,DAY)
        self.extra = dict(incident=self.start["incident"],day=DAY,reports=self.rest,
                          snapshot=dict(cash=48994.,positions={self.code:100},sellable={},open_keys=[]))

    def test_pending(self):
        self.assertEqual(len(self.start["pending"]),5)
        self.assertTrue(self.start["locked"])
        self.assertEqual(self.start["status"],"pending")
        self.assertEqual(self.start["cash"],48994.)
        self.assertEqual(self.start["positions"],{self.code:100})
        self.assertEqual(self.before,self.path.read_bytes())

    def test_delayed_duplicate_and_no_mutation(self):
        self.rest.append(receipt(*self.fill))
        self.rest.append(self.rest[0])
        final = inspect(self.path,DAY,self.extra)
        self.assertEqual(len(final["fills"]),1)
        self.assertEqual(final["pending"],[])
        self.assertEqual(final["status"],"matched")
        self.assertTrue(final["locked"])
        self.assertEqual(self.before,self.path.read_bytes())
        state = self.case.inspect(1)
        self.assertTrue(state["halt"])
        self.assertEqual(state["cash"],50000.)
        self.assertFalse(state["fills"])
        with self.assertRaises(ValueError):
            apply(self.path,DAY,"minute",**fixture.tick(1,42))
        with self.assertRaises(ValueError):
            inspect(self.path,DAY)

    def test_partial_awaiting_detail(self):
        self.rest[0] = receipt(self.key,"canceled",200)
        self.assertEqual(inspect(self.path,DAY,self.extra)["pending"],[self.key])
        self.rest.append(receipt(self.key,"trade",100,"second",10.,3.))
        self.extra["snapshot"].update(cash=47991.,positions={self.code:200})
        self.assertEqual(inspect(self.path,DAY,self.extra)["status"],"matched")

    def test_cash_or_position_discrepancy(self):
        for item in (dict(cash=48994.01),dict(positions={}),dict(sellable={self.code:100}),dict(open_keys=[self.key])):
            evidence = deepcopy(self.extra)
            evidence["snapshot"].update(item)
            result = inspect(self.path,DAY,evidence)
            self.assertTrue(result["locked"])
            self.assertEqual(result["status"],"mismatch")

    def test_bad_or_late_receipts(self):
        for args in (("41/999999","rejected",0),(self.key,"trade",100,"part",10.,5.),
                     (self.key,"filled",400),(self.key,"rejected",0),(self.key,"trade",10,"extra",10.,0.)):
            with self.assertRaises(ValueError):
                inspect(self.path,DAY,dict(self.extra,reports=self.rest+[receipt(*args)]))
        self.assertEqual(self.before,self.path.read_bytes())

    def test_event_binding(self):
        for change in (dict(incident="other"),dict(day=fixture.DAYS[2]),dict(reports="bad"),dict(override=True)):
            with self.assertRaises(ValueError):
                inspect(self.path,DAY,dict(self.extra,**change))
        self.rest.append(dict(day=fixture.DAYS[2],args=list(self.fill)))
        with self.assertRaisesRegex(ValueError,"wrong report day"):
            inspect(self.path,DAY,self.extra)
        with self.assertRaisesRegex(ValueError,"wrong day"):
            inspect(self.path,fixture.DAYS[2])

    def test_broken_previous_history(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE events SET command='{}' WHERE seq=1")
        with self.assertRaisesRegex(ValueError,"damaged history"):
            inspect(self.path,DAY)

    def test_tampered_schedule(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE schedule SET data='{}'")
        with self.assertRaisesRegex(ValueError,"schedule"):
            inspect(self.path,DAY)

    def test_cli(self):
        evidence = self.path.with_suffix(".json")
        evidence.write_text(json.dumps(self.extra),encoding="utf8")
        for args,code,status in (([],2,"pending"),(["--evidence",str(evidence)],0,"matched")):
            cmd = [sys.executable,str(Path(__file__).with_name("review188.py")),str(self.path),DAY,*args]
            result = subprocess.run(cmd,capture_output=True,timeout=30,
                                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.assertEqual(result.returncode,code,result.stderr)
            self.assertEqual(json.loads(result.stdout)["status"],status)
        self.assertEqual(self.before,self.path.read_bytes())


if __name__=="__main__":
    unittest.main()
