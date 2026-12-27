"""V225. All receipt sequences and databases are temporary fixtures."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

from minute_checkpoint import advance,begin
from order_guard import start,active
from order_journal import apply,digest,encode
from rejection_guard_core import REJECTION
from rejection_review_core import review
import test_paired177 as fixture

DAY = fixture.DAYS[1]


def receipt(*args):
    return dict(day=DAY,args=list(args))


class Rejection(unittest.TestCase):
    def setUp(self):
        self.case = fixture.PairedJournal()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.roll(1)
        self.path = self.case.db
        self.step(40)
        self.sent = self.step(41)["requests"]
        self.a = self.sent[0][0]
        self.b = self.sent[1][0]
        self.code = self.sent[1][1]

    def step(self,t,*items):
        return apply(self.path,DAY,"minute",**fixture.tick(1,t,items))

    def stop(self,*items):
        with self.assertRaisesRegex(ValueError,REJECTION):
            self.step(42,*items)
        self.assertEqual(self.case.inspect(1)["halt"],REJECTION)
        return review(self.path,DAY)

    def evidence(self,result):
        rest = [receipt(r[0],"canceled",0) for r in self.sent[2:]]
        return dict(incident=result["incident"],day=DAY,reports=rest,
                    snapshot=dict(cash=48994.,positions={self.code:100},sellable={},open_keys=[]))

    def test_mixed_valid_receipts_then_late_terminal(self):
        first = self.stop((self.a,"rejected",0),(self.b,"trade",100,"part",10.,6.),(self.a,"rejected",0))
        self.assertEqual(first["status"],"pending")
        self.assertEqual(first["rejected_at_stop"],[self.a])
        self.assertEqual(len(first["pending"]),4)
        saved = self.path.read_bytes()
        state = self.case.inspect(1)
        self.assertEqual(state["cash"],48994.)
        self.assertEqual(state["positions"],{self.code:100})
        self.assertEqual(len(state["orders"]),5)
        extra = self.evidence(first)
        extra["reports"].extend([receipt(self.b,"trade",100,"part",10.,6.),receipt(self.b,"canceled",100)])
        result = review(self.path,DAY,extra)
        self.assertEqual(result["status"],"matched")
        self.assertTrue(result["locked"])
        self.assertFalse(result["orders_allowed"])
        self.assertEqual(len(result["fills"]),1)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.case.inspect(1),state)

    def test_terminal_before_detail_and_wrong_snapshot(self):
        first = self.stop((self.b,"canceled",100),(self.a,"rejected",0))
        extra = self.evidence(first)
        self.assertEqual(review(self.path,DAY,extra)["status"],"pending")
        extra["reports"].append(receipt(self.b,"trade",100,"a",10.,6.))
        self.assertEqual(review(self.path,DAY,extra)["status"],"matched")
        for delta in [dict(cash=48995.),dict(sellable={self.code:100}),dict(positions={}),dict(open_keys=[self.b])]:
            bad = deepcopy(extra)
            bad["snapshot"].update(delta)
            self.assertEqual(review(self.path,DAY,bad)["status"],"mismatch")
        for bad in [dict(incident="other"),dict(day=fixture.DAYS[2]),
                    dict(reports=[receipt(self.a,"trade",100,"late",10.,6.)]),
                    dict(reports=[dict(day=fixture.DAYS[2],args=[self.b,"canceled",100])])]:
            with self.assertRaises(ValueError):
                review(self.path,DAY,dict(extra,**bad))

    def test_lock_survives_process_and_cannot_be_overwritten(self):
        reports = [(r[0],"rejected",0) for r in self.sent]
        result = self.stop(*reports)
        self.assertEqual(result["status"],"no_snapshot")
        saved = self.path.read_bytes()
        script = ("import sys; from order_journal import apply; "
                  "apply(sys.argv[1],sys.argv[2],'minute',minute=43,quotes={},reports=[])")
        proc = subprocess.run([sys.executable,"-c",script,str(self.path),DAY],capture_output=True,
                              timeout=60,cwd=Path(__file__).parent,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertNotEqual(proc.returncode,0)
        self.assertIn(REJECTION.encode(),proc.stderr)
        for action in ("seal","roll","report","intent","snapshot","minute"):
            with self.assertRaisesRegex(ValueError,REJECTION):
                apply(self.path,DAY,action)
        with self.assertRaisesRegex(ValueError,REJECTION):
            self.step(42,*reports)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(review(self.path,DAY),result)

    def test_cancel_failure_not_rejection(self):
        first = self.step(42,(self.a,"cancel_requested"),(self.a,"cancel_failed"))
        self.assertIsNone(first["state"]["halt"])
        self.assertEqual(len(first["unsettled"]),5)
        self.step(43,*[(r[0],"canceled",0) for r in self.sent])
        for t in range(44,47):
            self.assertFalse(self.step(t)["requests"])
        self.assertEqual(len(self.step(47)["requests"]),5)
        with self.assertRaisesRegex(ValueError,"not a paired"):
            review(self.path,DAY)

    def test_conflict_in_same_minute_never_approves(self):
        with self.assertRaisesRegex(ValueError,"terminal mismatch"):
            self.step(42,(self.a,"rejected",0),(self.a,"canceled",0))
        self.assertEqual(self.case.inspect(1)["minute"],41)
        with self.assertRaises(ValueError):
            review(self.path,DAY)
        with self.assertRaises(ValueError):
            self.step(42)

    def test_sell_and_previous_rejection(self):
        pos = dict.fromkeys(fixture.NAMES,100)
        state = start(DAY,5000.,pos,[],True)
        state.update(paired=True,morning_reference=[4.]+[10.]*6,sealed=False,mode="cash",remaining=0,
                     budget_policy="limited")
        begin(state)
        state,orders = advance(state,fixture.CODES,"first",**fixture.tick(1,40))
        self.assertEqual(len(orders),5)
        refusal = [(orders[0][0],"rejected",0)]
        data = fixture.tick(1,41,refusal)
        stopped,new = advance(state,fixture.CODES,"second",**data)
        self.assertFalse(new)
        self.assertEqual(stopped["positions"],pos)
        self.assertEqual(len(active(stopped)),4)
        self.assertEqual(stopped["halt"],REJECTION)
        legacy = dict(stopped,halt=None)
        with self.assertRaisesRegex(ValueError,"previous paired rejection"):
            advance(legacy,fixture.CODES,"third",**fixture.tick(1,42))

    def test_damaged_history_and_changed_post_state(self):
        self.stop((self.a,"rejected",0))
        with self.assertRaises(ValueError):
            review(self.path,fixture.DAYS[2])
        with closing(sqlite3.connect(self.path)) as db,db:
            seq,raw,payload,_ = db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 1").fetchone()
            forged = encode(dict(json.loads(payload),cash=49000.))
            db.execute("UPDATE events SET payload=?,checksum=? WHERE seq=?",(forged,digest(raw+"\n"+forged),seq))
        with self.assertRaisesRegex(ValueError,"cannot verify"):
            review(self.path,DAY)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE events SET checksum='bad' WHERE seq=1")
        with self.assertRaisesRegex(ValueError,"damaged history"):
            review(self.path,DAY)

    def test_cli_locked_even_if_matched(self):
        first = self.stop((self.a,"rejected",0),(self.b,"canceled",100))
        evidence = self.evidence(first)
        evidence["reports"].append(receipt(self.b,"trade",100,"fill",10.,6.))
        file = self.path.with_suffix(".json")
        file.write_text(json.dumps(evidence),encoding="utf8")
        cmd = [sys.executable,str(Path(__file__).with_name("Impulse_v225_guard.py")), "--review",str(self.path),DAY]
        for extra,rc in [([],2),(["--evidence",str(file)],0)]:
            proc = subprocess.run(cmd+extra,capture_output=True,timeout=60,
                                  creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.assertEqual(proc.returncode,rc,proc.stderr)
            info = json.loads(proc.stdout)
            self.assertEqual(info["status"],"matched" if rc==0 else "pending")
            self.assertTrue(info["locked"] and info["read_only"])
            self.assertFalse(info["orders_allowed"])


if __name__=="__main__":
    unittest.main()
