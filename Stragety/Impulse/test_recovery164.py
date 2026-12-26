# 离线合成测试 python Stragety/Impulse/test_recovery164.py。无实盘入口，见V164.md。
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from observation_core import VERSION
from order_guard import refill_day
from order_journal import initialize,apply
from recovery_checkpoint import exposure
from minute_checkpoint import begin,advance
from order_guard import start
from budget_checkpoint import roll_policy

DAYS = ["2026-07-31","2026-08-03","2026-08-04","2026-08-05","2026-08-06","2026-08-07"]
CODES = ["510300","600001","600002","600003","600004","600005","600006"]
NAMES = CODES[1:6]


def tick(d,t,items=()):
    quotes = {c:dict(day=DAYS[d],minute=t-2,code=c,close=10.,reference=10.,volume=50000.) for c in NAMES}
    return dict(minute=t,quotes=quotes,reports=[dict(day=DAYS[d],args=args) for args in items])


def evidence(d,price=None):
    ref = 10. if d==1 else 9.
    return dict(day=DAYS[d],minute=240,code=CODES[0],reference=ref,close=ref if price is None else price)


class JournalTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name)/"跨日.db"
        initialize(self.db,calendar=DAYS,universe=CODES,day=DAYS[0],cash=30000.,positions={},targets=[],
                   stress=True,budget_policy="limited",stepped=True)
        self.cash = 30000.
        self.pos = {}
        self.seal(0)

    def inspect(self,d):
        return apply(self.db,DAYS[d],"inspect")["state"]

    def roll(self,d,**extra):
        signal = dict(version=VERSION,date=DAYS[d],codes=CODES,targets=NAMES,mode="dip",remaining=12-d)
        if d==1:
            signal["anchor"] = dict(evidence(1),minute=30,volume=20000.)
        signal.update(extra)
        account = dict(day=DAYS[d],positions=self.pos,cash=self.cash,sellable=self.pos,open_keys=[])
        return apply(self.db,DAYS[d-1],"roll",signal=signal,actions={},account=account)["state"]

    def step(self,d,t,items=()):
        return apply(self.db,DAYS[d],"minute",**tick(d,t,items))

    def seal(self,d,**extra):
        return apply(self.db,DAYS[d],"seal",positions=self.pos,cash=self.cash,open_keys=[],
                     sellable={} if d==1 else self.pos,**extra)["state"]

    def enter(self):
        self.roll(1)
        self.step(1,40)
        requests = self.step(1,41)["requests"]
        self.assertEqual([x[3] for x in requests],[200]*5)
        self.step(1,42,[(r[0],"filled",200) for r in requests])
        self.step(1,43,[(r[0],"trade",200,r[0],10.,6.) for r in requests])
        for t in range(44,61):
            self.assertFalse(self.step(1,t)["created"])
        self.cash = 19970.
        self.pos = dict.fromkeys(NAMES,200)

    def third(self):
        self.enter()
        for d in [1,2]:
            closed = self.seal(d,benchmark=evidence(d))
            self.assertNotIn("confirmed",closed["recovery"])
            self.assertEqual(closed,self.seal(d,benchmark=evidence(d)))
            self.assertTrue(self.roll(d+1)["finished"])

    def positive(self):
        self.third()
        self.assertTrue(self.seal(3,benchmark=evidence(3,9.1))["recovery"]["confirmed"])
        state = self.roll(4)
        self.assertTrue(refill_day(state))
        self.assertFalse(state["finished"])
        self.step(4,40)

    def test_partial_refill(self):
        self.positive()
        requests = self.step(4,41)["requests"]
        self.assertEqual([x[3] for x in requests],[300]*5)
        self.assertFalse(self.step(4,41)["requests"])
        key = requests[0][0]
        items = [(key,"canceled",100)]+[(x[0],"rejected",0) for x in requests[1:]]
        self.assertEqual(self.step(4,42,items)["unsettled"],[key])
        fill = [(key,"trade",100,"trade",10.,6.)]
        self.step(4,43,fill)
        state = self.step(4,44,fill)["state"]
        code = NAMES[0]
        self.assertEqual(state["initial_budget"][code],3994.)
        self.assertEqual(state["budget"][code],2988.)
        self.assertEqual(state["positions"][code],300)
        self.assertEqual(state["sellable"][code],200)
        self.assertEqual(state["cash"],18964.)
        self.step(4,45)
        self.assertFalse(self.step(4,46)["requests"])
        self.assertEqual(self.step(4,47)["requests"][0][3],200)

    def test_no_repeat_fifth_day(self):
        self.positive()
        for t in range(41,61):
            data = tick(4,t)
            for q in data["quotes"].values():
                q["volume"] = 0.
            self.assertFalse(apply(self.db,DAYS[4],"minute",**data)["created"])
        self.seal(4)
        state = self.roll(5)
        self.assertFalse(refill_day(state))
        self.assertEqual(exposure(state),1.)
        self.assertTrue(state["finished"])

    def test_no_old_target_top_up_when_selling(self):
        self.positive()
        old = CODES[-1]
        held = dict.fromkeys(NAMES[:-1],200)
        held[old] = 100
        state = start(DAYS[4],21000.,held,NAMES,True)
        state.update(sealed=False,budget_policy="limited",mode="dip",remaining=8,
                     recovery=self.inspect(4)["recovery"])
        begin(state)
        self.assertFalse(refill_day(state))
        self.assertFalse(state["finished"])
        for t in range(40,61):
            data = tick(4,t)
            data["quotes"][old] = dict(data["quotes"][NAMES[0]],code=old)
            key = "40/"+old
            if t==41:
                data["reports"] = [dict(day=DAYS[4],args=(key,"filled",100))]
            if t==42:
                data["reports"] = [dict(day=DAYS[4],args=(key,"trade",100,"sell",10.,7.))]
            state,orders = advance(state,CODES,str(t),**data)
            if t==40:
                self.assertEqual(orders,[(key,old,-1,100,9.9)])
            elif t==60:
                self.assertEqual([o[1] for o in orders],[NAMES[-1]])
                self.assertEqual(state["budget"],{NAMES[-1]:7498.25})
            else:
                self.assertFalse(orders)

    def test_late_sale_prevents_new_buys(self):
        self.positive()
        old = CODES[-1]
        state = start(DAYS[4],21000.,{old:100},NAMES,True)
        state.update(sealed=False,budget_policy="limited",mode="dip",remaining=8,
                     recovery=self.inspect(4)["recovery"])
        begin(state)
        for t in range(40,61):
            data = tick(4,t)
            data["quotes"][old] = dict(data["quotes"][NAMES[0]],code=old)
            state,orders = advance(state,CODES,str(t),**data)
            self.assertTrue(all(o[2]==-1 for o in orders))
        self.assertTrue(state["skipped"])
        self.assertIsNone(state["budget"])
        self.assertFalse(state["finished"])

    def test_next_round_does_not_reuse_confirmation(self):
        self.positive()
        prior = self.inspect(4)
        prior.update(remaining=0,sealed=True)
        state = start(DAYS[5],19970.,self.pos,NAMES,True)
        signal = dict(version=VERSION,codes=CODES,mode="dip",date=DAYS[5],remaining=11,targets=NAMES,
                      anchor=dict(evidence(5),minute=30,volume=1000.))
        roll_policy(prior,state,signal)
        begin(state)
        self.assertEqual(state["recovery"]["closes"],[])
        self.assertNotIn("confirmed",state["recovery"])
        self.assertEqual(exposure(state),.5)
        self.assertFalse(refill_day(state))

    def test_exact_flat_after_adjustment(self):
        self.third()
        self.seal(3,benchmark=evidence(3))
        state = self.roll(4)
        self.assertEqual(exposure(state),.5)
        self.assertTrue(state["finished"])

    def test_no_unverified_flag(self):
        with self.assertRaisesRegex(ValueError,"signal fields"):
            self.roll(1,confirmed=True)
        self.assertTrue(self.inspect(0)["halt"])

    def test_wrong_anchor(self):
        with self.assertRaisesRegex(ValueError,"snapshot"):
            self.roll(1,anchor=dict(evidence(1),minute=31,volume=20.))

    def test_missing_confirmation(self):
        self.third()
        with self.assertRaisesRegex(ValueError,"benchmark fields"):
            self.seal(3)
        self.assertFalse(self.inspect(3)["sealed"])
        with self.assertRaises(ValueError):
            self.roll(4)

    def test_wrong_anchor_reference(self):
        self.enter()
        with self.assertRaisesRegex(ValueError,"anchor mismatch"):
            self.seal(1,benchmark=dict(evidence(1),reference=9.9))

    def test_conflicting_close(self):
        self.third()
        self.seal(3,benchmark=evidence(3,8.9))
        with self.assertRaisesRegex(ValueError,"conflicting close"):
            self.seal(3,benchmark=evidence(3,9.1))
        self.assertFalse(self.inspect(3)["recovery"]["confirmed"])
        with self.assertRaises(ValueError):
            self.roll(4)

    def test_failed_reconciliation_no_decision(self):
        self.third()
        self.cash -= 100.
        state = self.seal(3,benchmark=evidence(3,9.1))
        self.assertTrue(state["halt"])
        self.assertFalse(state["sealed"])
        self.assertNotIn("confirmed",state["recovery"])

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
        result = subprocess.run([sys.executable,"-c",script,str(self.db),DAYS[d],command,
                                 json.dumps(inputs),"before" if before else "after"],
                                cwd=Path(__file__).parent,capture_output=True,timeout=40,
                                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual(result.returncode,71 if before else 72,result.stderr)

    def test_interruptions(self):
        self.third()
        data = dict(cash=self.cash,positions=self.pos,sellable=self.pos,open_keys=[],benchmark=evidence(3,9.1))
        self.crash("seal",3,data,True)
        self.assertNotIn("confirmed",self.inspect(3)["recovery"])
        self.crash("seal",3,data,False)
        state = self.seal(3,benchmark=evidence(3,9.1))
        self.assertTrue(state["recovery"]["confirmed"])
        self.assertEqual(len(state["recovery"]["closes"]),3)
        self.roll(4)
        self.step(4,40)
        self.crash("minute",4,tick(4,41),True)
        self.assertIsNone(self.inspect(4)["budget"])
        self.crash("minute",4,tick(4,41),False)
        again = self.step(4,41)
        self.assertEqual(len(again["unsettled"]),5)
        self.assertFalse(again["requests"])
        self.assertFalse(again["created"])


if __name__=="__main__":
    unittest.main()
