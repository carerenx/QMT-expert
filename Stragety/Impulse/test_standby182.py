# 离线合成核验 python Stragety/Impulse/test_standby182.py。无实盘入口，见V182.md。
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import pandas as pd
from order_journal import initialize,apply
from initial_clock_core import infer

DATES = pd.bdate_range("2025-03-03",periods=45).strftime("%Y-%m-%d").tolist()
CODES = ["510300","600001","600002","600003","600004","600005","600006"]
DAYS = DATES[39:]


def close(day):
    return dict(day=day,codes=CODES,minute=240,close=[4.]+[10.]*6,reference=[4.]+[10.]*6,
                turnover=[2e8]*7,upper=[2e8]*7)


def quotes(day,price):
    stamp = day+"T10:00:00+08:00"
    data = dict(time=stamp,bar_times=[stamp]*7,complete=True,codes=CODES,
                close=[price]+[10.]*6,reference=[4.]+[10.]*6,volume=[10000.]*7)
    return dict(minute=data,five=deepcopy(data))


def prior():
    result = []
    for day in DATES[20:40]:
        price = 4.2 if day==DAYS[0] else 4.
        result.append(dict(quotes=quotes(day,price),bars=dict(minute=close(day),five=close(day))))
    return dict(warmup=[close(day) for day in DATES[:20]],dates=DATES[:40],sessions=result)


class Standby(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/"等待.db"
        self.history = [close(day) for day in DATES[20:40]]
        self.inputs = prior()

    def start(self):
        initialize(self.db,calendar=DAYS,universe=CODES,budget_policy="limited",stepped=True,
                   day=DAYS[0],cash=50000.,positions={},targets=[],stress=True,
                   paired_history=self.history,clock_inputs=self.inputs)

    def inspect(self,i):
        return apply(self.db,DAYS[i],"inspect")["state"]

    def account(self):
        return dict(cash=50000.,positions={},sellable={},open_keys=[])

    def opening(self,i):
        return dict(account=dict(self.account(),day=DAYS[i]),actions={},quotes=quotes(DAYS[i],4.2))

    def seal(self,i):
        bars = dict(minute=close(DAYS[i]),five=close(DAYS[i]))
        return apply(self.db,DAYS[i],"seal",**self.account(),bars=bars)

    def test_countdown_and_expiry(self):
        self.start()
        self.assertEqual(self.inspect(0)["standby"],2)
        for i in (1,2):
            state = apply(self.db,DAYS[i-1],"roll",**self.opening(i))["state"]
            self.assertTrue(state["finished"])
            self.assertEqual(state["targets"],[])
            self.assertEqual(state["standby"],2-i)
            self.assertEqual(self.seal(i),self.seal(i))
            self.assertEqual(self.inspect(i)["standby"],2-i)
        state = apply(self.db,DAYS[2],"roll",**self.opening(3))["state"]
        self.assertEqual(state["mode"],"jump")
        self.assertEqual(state["targets"],CODES[1:6])
        self.assertFalse(state["finished"])
        self.assertEqual(state["clock_record"]["initial"],2)

    def test_single_day_off(self):
        self.inputs["sessions"][-1]["quotes"] = quotes(DAYS[0],4.)
        self.inputs["sessions"][-2]["quotes"] = quotes(DATES[38],4.2)
        self.start()
        self.assertEqual(self.inspect(0)["standby"],1)
        apply(self.db,DAYS[0],"roll",**self.opening(1))
        self.seal(1)
        self.assertEqual(apply(self.db,DAYS[1],"roll",**self.opening(2))["state"]["mode"],"jump")

    def test_dip_or_empty(self):
        for price,left in ((3.8,11),(4.,0)):
            self.inputs["sessions"][-1]["quotes"] = quotes(DAYS[0],price)
            result = infer(CODES,DAYS[1],self.history,self.inputs)
            self.assertEqual(result["standby"],left)

    def test_unknown_countdown(self):
        for day,item in zip(self.inputs["dates"][20:],self.inputs["sessions"],strict=True):
            item["quotes"] = quotes(day,4.2)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.start()
        self.assertFalse(self.db.exists())

    def test_conflict(self):
        self.inputs["sessions"][-1]["quotes"]["five"]["close"][0] = 4.
        with self.assertRaisesRegex(ValueError,"signal conflict"):
            self.start()
        self.assertFalse(self.db.exists())

    def test_late_date(self):
        self.inputs["dates"][-1] = DAYS[1]
        with self.assertRaisesRegex(ValueError,"invalid clock"):
            self.start()

    def test_history_difference(self):
        self.history[-1]["close"][1] = 10.01
        with self.assertRaisesRegex(ValueError,"histories differ"):
            self.start()

    def test_unverified_old_reference(self):
        self.inputs["sessions"][0]["bars"]["five"]["reference"][0] = 4.01
        with self.assertRaisesRegex(ValueError,"reference changed"):
            self.start()

    def test_missing_prior(self):
        self.inputs["sessions"].pop()
        with self.assertRaisesRegex(ValueError,"calendar"):
            self.start()

    def test_too_long(self):
        dates = pd.bdate_range(end=DAYS[0],periods=61)
        self.inputs["dates"] = dates.strftime("%Y-%m-%d").tolist()
        self.inputs["sessions"] *= 2
        self.inputs["sessions"].append(self.inputs["sessions"][0])
        with self.assertRaisesRegex(ValueError,"history length"):
            self.start()
        self.assertFalse(self.db.exists())

    def test_external_countdown(self):
        self.inputs["standby"] = 0
        with self.assertRaisesRegex(ValueError,"clock evidence"):
            self.start()

    def test_roll_refuses_override(self):
        self.start()
        with self.assertRaisesRegex(ValueError,"paired roll"):
            apply(self.db,DAYS[0],"roll",**self.opening(1),standby=0)
        self.assertEqual(self.inspect(0)["standby"],2)
        self.assertTrue(self.inspect(0)["halt"])

    def test_crash_at_roll(self):
        self.start()
        code = """
import json,os,sys,order_journal
original = order_journal.append
def stop(db,command,state):
    original(db,command,state)
    os._exit(71)
if sys.argv[4]=="before":
    order_journal.append = stop
order_journal.apply(sys.argv[1],sys.argv[2],"roll",**json.loads(sys.argv[3]))
os._exit(72)
"""
        for when in ("before","after"):
            result = subprocess.run([sys.executable,"-c",code,str(self.db),DAYS[0],json.dumps(self.opening(1)),when],
                                    cwd=Path(__file__).parent,timeout=40,capture_output=True,
                                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.assertEqual(result.returncode,71 if when=="before" else 72,result.stderr)
            i = int(when=="after")
            self.assertEqual(self.inspect(i)["standby"],2-i)
        with self.assertRaisesRegex(ValueError,"wrong session"):
            apply(self.db,DAYS[0],"roll",**self.opening(1))
        self.assertEqual(self.inspect(1)["standby"],1)
        self.assertEqual(self.inspect(1)["orders"],{})
        self.assertTrue(self.seal(1)["matched"])


if __name__=="__main__":
    unittest.main()
