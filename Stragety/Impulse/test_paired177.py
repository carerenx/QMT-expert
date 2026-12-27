# 离线合成核验 python Stragety/Impulse/test_paired177.py。无实盘入口，见V177.md。
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from order_guard import refill_day
from order_journal import apply,initialize
from recovery_checkpoint import exposure

CODES = ["510300","600001","600002","600003","600004","600005","600006"]
DATES = pd.bdate_range("2025-03-03",periods=26).strftime("%Y-%m-%d").tolist()
DAYS = DATES[19:]
NAMES = CODES[1:6]


def bar(day,price,ref):
    return dict(day=day,codes=CODES,minute=240,close=[price]+[10.]*6,reference=[ref]+[10.]*6,
                turnover=[2e8]*7,upper=[2e8]*7)


def quotes(d,second=3.801):
    stamp = DAYS[d]+"T10:00:00+08:00"
    ref = 4. if d==1 else 3.8
    q = dict(time=stamp,codes=CODES,complete=True,bar_times=[stamp]*7,
             reference=[ref]+[10.]*6,close=[3.8]+[10.]*6,volume=[50000.]*7)
    other = deepcopy(q)
    other["close"][0] = second
    return dict(minute=q,five=other)


def tick(d,t,items=()):
    data = {c:dict(day=DAYS[d],minute=t-2,code=c,close=10.,reference=10.,volume=50000.) for c in NAMES}
    return dict(minute=t,quotes=data,reports=[dict(day=DAYS[d],args=args) for args in items])


class PairedJournal(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/"双源.db"
        self.cash = 50000.
        self.pos = {}
        seed = [bar(day,4.,4.) for day in DATES[:20]]
        initialize(self.db,day=DAYS[0],calendar=DAYS,universe=CODES,positions={},targets=[],cash=self.cash,
                   stress=True,stepped=True,budget_policy="limited",paired_history=seed)

    def inspect(self,d):
        return apply(self.db,DAYS[d],"inspect")["state"]

    def count(self):
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute("SELECT count(*) FROM paired_history").fetchone()[0]

    def opening(self,d):
        account = dict(day=DAYS[d],positions=self.pos,sellable=self.pos,cash=self.cash,open_keys=[])
        return dict(account=account,actions={},quotes=quotes(d))

    def roll(self,d):
        return apply(self.db,DAYS[d-1],"roll",**self.opening(d))["state"]

    def close(self,d,price=3.8):
        item = bar(DAYS[d],price,4. if d==1 else 3.8)
        return dict(bars=dict(minute=item,five=deepcopy(item)),cash=self.cash,positions=self.pos,
                    sellable={} if d==1 else self.pos,open_keys=[])

    def enter(self):
        state = self.roll(1)
        self.assertEqual(state["targets"],NAMES)
        self.assertEqual(state["recovery"]["second_anchor"]["close"],3.801)
        self.assertEqual(exposure(state),.5)
        apply(self.db,DAYS[1],"minute",**tick(1,40))
        requests = apply(self.db,DAYS[1],"minute",**tick(1,41))["requests"]
        self.assertEqual(len(requests),5)
        quantity = requests[0][3]
        self.assertEqual({r[3] for r in requests},{quantity})
        done = [(r[0],"filled",quantity) for r in requests]
        fills = [(r[0],"trade",quantity,r[0],10.,6.) for r in requests]
        apply(self.db,DAYS[1],"minute",**tick(1,42,done))
        apply(self.db,DAYS[1],"minute",**tick(1,43,fills))
        for t in range(44,61):
            self.assertFalse(apply(self.db,DAYS[1],"minute",**tick(1,t))["created"])
        self.cash -= 5*(quantity*10.+6.)
        self.pos = dict.fromkeys(NAMES,quantity)

    def third(self):
        self.enter()
        for d in (1,2):
            record = apply(self.db,DAYS[d],"seal",**self.close(d))
            self.assertTrue(record["matched"])
            self.assertEqual(record,apply(self.db,DAYS[d],"seal",**self.close(d)))
            self.assertNotIn("confirmed",record["state"]["recovery"])
            self.assertEqual(self.count(),20+d)
            self.assertTrue(self.roll(d+1)["finished"])

    def test_no_supplied_signal(self):
        data = self.opening(1)
        data["signal"] = dict(mode="cash",remaining=0,targets=[])
        with self.assertRaisesRegex(ValueError,"paired roll"):
            apply(self.db,DAYS[0],"roll",**data)
        self.assertTrue(self.inspect(0)["halt"])
        with self.assertRaises(ValueError):
            self.roll(1)

    def test_missing_source(self):
        data = self.opening(1)
        del data["quotes"]["five"]
        with self.assertRaisesRegex(ValueError,"both sources"):
            apply(self.db,DAYS[0],"roll",**data)
        self.assertEqual(self.inspect(0)["orders"],{})

    def test_conflicting_opening(self):
        data = self.opening(1)
        data["quotes"] = quotes(1,3.9)
        with self.assertRaisesRegex(ValueError,"signal conflict"):
            apply(self.db,DAYS[0],"roll",**data)
        self.assertTrue(self.inspect(0)["halt"])

    def test_revised_prior(self):
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute("UPDATE paired_history SET bar='{}' WHERE day=?",(DATES[10],))
        with self.assertRaisesRegex(ValueError,"history changed"):
            self.roll(1)

    def test_bad_stamp(self):
        data = self.opening(1)
        data["quotes"]["five"]["bar_times"][0] = DAYS[1]+"T09:59:00+08:00"
        with self.assertRaisesRegex(ValueError,"stale"):
            apply(self.db,DAYS[0],"roll",**data)

    def test_no_single_close(self):
        self.enter()
        data = self.close(1)
        data["benchmark"] = data.pop("bars")["minute"]
        with self.assertRaisesRegex(ValueError,"paired seal"):
            apply(self.db,DAYS[1],"seal",**data)
        self.assertEqual(self.count(),20)

    def test_bad_reference(self):
        self.enter()
        data = self.close(1)
        for item in data["bars"].values():
            item["reference"][0] = 3.99
        with self.assertRaisesRegex(ValueError,"reference changed"):
            apply(self.db,DAYS[1],"seal",**data)

    def test_close_disagreement(self):
        self.third()
        data = self.close(3,3.802)
        data["bars"]["five"]["close"][0] = 3.803
        with self.assertRaisesRegex(ValueError,"close conflict"):
            apply(self.db,DAYS[3],"seal",**data)
        self.assertEqual(self.count(),22)
        self.assertNotIn("confirmed",self.inspect(3)["recovery"])

    def test_conflict_or_bypass(self):
        self.third()
        with self.assertRaisesRegex(ValueError,"confirmation conflict"):
            apply(self.db,DAYS[3],"seal",**self.close(3,3.801))
        state = self.inspect(3)
        self.assertTrue(state["halt"])
        self.assertFalse(state["sealed"])
        self.assertNotIn("confirmed",state["recovery"])
        self.assertEqual(self.count(),22)
        with self.assertRaises(ValueError):
            apply(self.db,DAYS[3],"seal",**self.close(3,3.802))
        with self.assertRaises(ValueError):
            self.roll(4)
        self.assertEqual(self.inspect(3)["orders"],{})

    def test_no_confirmation_on_balance_mismatch(self):
        self.third()
        self.cash -= 1.
        result = apply(self.db,DAYS[3],"seal",**self.close(3,3.802))
        self.assertFalse(result["matched"])
        self.assertNotIn("confirmed",result["state"]["recovery"])
        self.assertEqual(self.count(),22)

    def test_nonpositive(self):
        self.third()
        record = apply(self.db,DAYS[3],"seal",**self.close(3))
        self.assertFalse(record["state"]["recovery"]["confirmed"])
        state = self.roll(4)
        self.assertEqual(exposure(state),.5)
        self.assertTrue(state["finished"])
        self.assertFalse(refill_day(state))

    def crash(self,command,d,inputs,before):
        script = """
import sys,os,json,order_journal
normal = order_journal.append
def interrupt(db,command,state):
    normal(db,command,state)
    os._exit(71)
if sys.argv[5]=="before":
    order_journal.append = interrupt
order_journal.apply(sys.argv[1],sys.argv[2],sys.argv[3],**json.loads(sys.argv[4]))
os._exit(72)
"""
        proc = subprocess.run([sys.executable,"-c",script,str(self.db),DAYS[d],command,
                               json.dumps(inputs),"before" if before else "after"],
                              cwd=Path(__file__).parent,capture_output=True,timeout=40,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual(proc.returncode,71 if before else 72,proc.stderr)

    def test_atomic_restart(self):
        self.third()
        data = self.close(3,3.802)
        self.crash("seal",3,data,True)
        self.assertNotIn("confirmed",self.inspect(3)["recovery"])
        self.assertEqual(self.count(),22)
        self.crash("seal",3,data,False)
        again = apply(self.db,DAYS[3],"seal",**data)["state"]
        self.assertTrue(again["recovery"]["confirmed"])
        self.assertEqual(self.count(),23)
        state = self.roll(4)
        self.assertTrue(refill_day(state))
        self.assertEqual(exposure(state),1.)
        apply(self.db,DAYS[4],"minute",**tick(4,40))
        self.crash("minute",4,tick(4,41),True)
        self.assertIsNone(self.inspect(4)["budget"])
        self.crash("minute",4,tick(4,41),False)
        result = apply(self.db,DAYS[4],"minute",**tick(4,41))
        self.assertEqual(len(result["unsettled"]),5)
        self.assertFalse(result["created"])
        self.assertFalse(result["requests"])


if __name__=="__main__":
    unittest.main()
