# 离线合成测试 python Stragety/Impulse/test_restart152.py。无实盘入口，见 V152.md。
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from minute_checkpoint import advance,begin
from observation_core import VERSION
from order_guard import start
from order_journal import initialize,apply


DAYS = ["2026-07-31","2026-08-03","2026-08-04"]
CODES = ["510300","600001","600002","600003","600004","600005","600006","600007"]
NAMES = CODES[1:6]
DAY = DAYS[1]


def tick(t,items=(),names=NAMES):
    quotes = {c:dict(code=c,day=DAY,minute=t-2,close=10.,volume=20000,reference=10.) for c in names}
    return dict(minute=t,quotes=quotes,reports=[dict(day=DAY,args=args) for args in items])


class MinuteTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"日内.db"
        initialize(self.path,calendar=DAYS,universe=CODES,budget_policy="lots",stepped=True,
                   day=DAYS[0],cash=30000.,positions={},targets=[],stress=True)
        self.empty = dict(cash=30000.,positions={},sellable={},open_keys=[])
        signal = dict(version=VERSION,date=DAY,codes=CODES,mode="dip",remaining=11,targets=NAMES)
        apply(self.path,DAYS[0],"seal",**self.empty)
        apply(self.path,DAYS[0],"roll",signal=signal,account=dict(day=DAY,**self.empty),actions={})
        self.assertFalse(self.step(tick(40))["created"])

    def step(self,data):
        return apply(self.path,DAY,"minute",**data)

    def inspect(self):
        return apply(self.path,DAY,"inspect")["state"]

    def crash(self,phase):
        script = """
import json
import os
import sys
import order_journal

def fail(db,command,state):
    normal(db,command,state)
    os._exit(71)

normal = order_journal.append
if sys.argv[4]=="before":
    order_journal.append = fail
order_journal.apply(sys.argv[1],sys.argv[2],"minute",**json.loads(sys.argv[3]))
os._exit(72)
"""
        proc = subprocess.run([sys.executable,"-c",script,str(self.path),DAY,json.dumps(tick(41)),phase],
                              cwd=Path(__file__).parent,timeout=40,capture_output=True,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual(proc.returncode,71 if phase=="before" else 72,proc.stderr)

    def test_before_commit(self):
        self.crash("before")
        state = self.inspect()
        self.assertEqual(state["minute"],40)
        self.assertIsNone(state["budget"])
        self.assertFalse(state["orders"])
        self.assertEqual(len(self.step(tick(41))["requests"]),5)

    def test_after_commit_no_resend(self):
        self.crash("after")
        state = self.inspect()
        self.assertEqual(len(state["orders"]),5)
        self.assertEqual(sum(state["initial_budget"].values()),15000.)
        again = self.step(tick(41))
        self.assertEqual(again["state"],state)
        self.assertFalse(again["created"])
        self.assertFalse(again["requests"])
        self.assertEqual(len(again["unsettled"]),5)
        self.assertFalse(self.step(tick(42))["requests"])

    def test_minute_gap(self):
        with self.assertRaisesRegex(ValueError,"gap"):
            self.step(tick(42))
        self.assertTrue(self.inspect()["halt"])
        with self.assertRaises(ValueError):
            self.step(tick(41))

    def test_changed_price(self):
        self.step(tick(41))
        update = tick(41)
        update["quotes"][NAMES[0]]["close"] += .01
        with self.assertRaisesRegex(ValueError,"conflicting"):
            self.step(update)
        self.assertTrue(self.inspect()["halt"])

    def test_no_bypass(self):
        with self.assertRaisesRegex(ValueError,"minute required"):
            apply(self.path,DAY,"intent",key="k",code=NAMES[0],side=1,qty=100,limit=5.)
        self.assertTrue(self.inspect()["halt"])

    def test_early_seal(self):
        with self.assertRaisesRegex(ValueError,"unfinished"):
            apply(self.path,DAY,"seal",**self.empty)
        self.assertFalse(self.inspect()["sealed"])

    def test_expired_quote(self):
        data = tick(41)
        data["quotes"][NAMES[0]]["minute"] = 40
        with self.assertRaisesRegex(ValueError,"quote time"):
            self.step(data)
        self.assertIsNone(self.inspect()["budget"])

    def test_fault_in_same_batch_rolls_back_valid_message(self):
        key = self.step(tick(41))["requests"][0][0]
        reports = [(key,"trade",100,"a",10.,6.),("unknown","rejected",0)]
        with self.assertRaisesRegex(ValueError,"unknown intent"):
            self.step(tick(42,reports))
        state = self.inspect()
        self.assertTrue(state["halt"])
        self.assertEqual(state["minute"],41)
        self.assertFalse(state["fills"])
        self.assertEqual(state["cash"],30000.)

    def test_partial_then_duplicate_detail(self):
        requests = self.step(tick(41))["requests"]
        key = requests[0][0]
        reports = [(r[0],"rejected",0) for r in requests[1:]]
        reports.append((key,"canceled",100))
        result = self.step(tick(42,reports))
        self.assertEqual(result["unsettled"],[key])
        detail = [(key,"trade",100,"partial",10.,6.)]
        self.assertFalse(self.step(tick(43,detail))["unsettled"])
        self.assertEqual(self.step(tick(44,detail))["state"]["cash"],28994.)
        self.step(tick(45))
        self.assertFalse(self.step(tick(46))["requests"])
        self.assertEqual(self.step(tick(47))["requests"][0][3],100)


class ExitTest(unittest.TestCase):
    def opening(self,rotation):
        names = NAMES if rotation else []
        state = start(DAY,30000.,{CODES[-1]:200,CODES[-2]:200},names,True)
        state.update(budget_policy="full",mode="jump" if rotation else "cash",sealed=False)
        begin(state)
        return state

    def step(self,state,t,items=(),mute=None):
        data = tick(t,items,set(state["opening"])|set(state["targets"]))
        if mute:
            data["quotes"][mute]["volume"] = 0
        return advance(state,CODES,str(t),**data)

    def test_separate_sale_and_buy_gate(self):
        state,requests = self.step(self.opening(True),40,mute=CODES[-1])
        self.assertEqual(len(requests),1)
        state,more = self.step(state,41)
        self.assertEqual([r[1] for r in more],[CODES[-1]])
        for t in range(42,61):
            state,batch = self.step(state,t)
            self.assertFalse(batch)
        self.assertTrue(state["skipped"])
        self.assertFalse(state["finished"])
        reports = []
        for key in state["orders"]:
            reports.append((key,"filled",200))
            reports.append((key,"trade",200,key,10.,7.))
        state,batch = self.step(state,61,reports)
        self.assertFalse(batch)
        self.assertIsNone(state["budget"])
        self.assertTrue(state["finished"])

    def test_only_cash_extends(self):
        for rotation in (False,True):
            state = self.opening(rotation)
            for t in range(40,61):
                data = tick(t,names=set(state["opening"])|set(state["targets"]))
                if t<60:
                    for quote in data["quotes"].values():
                        quote["volume"] = 0
                state,requests = advance(state,CODES,str(t),**data)
            self.assertEqual(state["extended"],not rotation)
            self.assertEqual(len(requests),0 if rotation else 2)
            self.assertTrue(all(r[2]==-1 for r in requests))


if __name__=="__main__":
    unittest.main()
