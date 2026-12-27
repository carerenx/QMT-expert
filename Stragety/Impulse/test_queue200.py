# 离线测试 python Stragety/Impulse/test_queue200.py。临时资料不进入真实观察。见V200.md。
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pandas as pd
import Impulse_v200_queue as app
from observation_core import VERSION
from watch_queue_core import initial,prepare_day,explain
from watch_review_core import review

CODES = app.CODES
DAYS = pd.bdate_range("2026-11-30",periods=22).strftime("%Y-%m-%d").tolist()
DAY = DAYS[20]


def fake():
    n = len(CODES)
    prices = [4.]+[10.]*(n-1)
    amounts = [2e8]*n
    prior = dict(codes=CODES,dates=DAYS[:20],close=[prices.copy() for _ in range(20)],
                 reference=[prices.copy() for _ in range(20)],turnover=[amounts.copy() for _ in range(20)],
                 upper=[amounts.copy() for _ in range(20)])
    state = dict(mode="cash",targets=[],codes=CODES,version=VERSION,date=DAYS[19],remaining=0)
    stamp = DAY+"T10:00:00+08:00"
    price = [3.8]+[9.]*10+[10.]*(n-11)
    minute = dict(codes=CODES,bar_times=[stamp]*n,time=stamp,complete=True,close=price,
                  volume=[30000]*n,reference=prices.copy())
    pair = dict(minute=minute,five=deepcopy(minute))
    counters = {c:dict(one=30000,old_ok=True) for c in CODES}
    return dict(prior=prior,state=state,codes=CODES,sessions=DAYS[:21]),pair,counters


class Queue(unittest.TestCase):
    def setUp(self):
        self.data,self.q,self.counters = fake()
        self.week = initial(self.data["prior"])
        self.plan = prepare_day(self.data,self.week)

    def run_day(self):
        return explain(self.data,self.plan,self.q,self.counters)

    def test_go_outside(self):
        self.assertEqual(self.week,CODES[1:11])
        result = self.run_day()
        self.assertEqual(result["outside"],CODES[11:16])
        self.assertEqual(result["targets"],CODES[11:16])
        for steps in result["checks"].values():
            self.assertEqual([r["status"] for r in steps],["move"]*10+["selected"]*5)

    def test_zero_on_critical_outsider(self):
        for q in self.q.values():
            q["volume"][11] = 0
        self.counters[CODES[11]].update(one=0,old_ok=False)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.run_day()

    def test_conflict_between_prices(self):
        self.q["five"]["close"][10] = 10.
        with self.assertRaisesRegex(ValueError,"disagree"):
            self.run_day()

    def test_low_high_rankings(self):
        for t in self.data["prior"]["turnover"]:
            t[2] = 1.
        self.plan = prepare_day(self.data,self.week)
        self.assertEqual(self.plan["added"],[CODES[11]])
        self.assertEqual(self.plan["uncertain"],[CODES[2]])
        self.assertEqual(self.plan["queues"]["upper"]["dip"]["first_outside"]["code"],CODES[12])
        self.assertEqual(self.run_day()["targets"],CODES[11:16])
        for q in self.q.values():
            q["close"][2] = 10.
        with self.assertRaisesRegex(ValueError,"disagree"):
            self.run_day()

    def test_no_trigger(self):
        for q in self.q.values():
            q["close"][0] = 4.
        self.assertFalse(self.run_day()["checks"])

    def test_trigger_without_candidates(self):
        for q in self.q.values():
            q["close"][1:] = [9.]*(len(CODES)-1)
        with self.assertRaisesRegex(ValueError,"without complete"):
            self.run_day()

    def test_carry(self):
        self.data["state"].update(mode="jump",remaining=2,targets=CODES[15:20])
        self.plan = prepare_day(self.data,self.week)
        self.assertFalse(self.plan["queues"])
        self.assertEqual(self.plan["always"],CODES[:1]+CODES[15:20])
        self.assertTrue(self.run_day()["carried"])
        self.assertFalse(self.run_day()["checks"])

    def test_bad_plan(self):
        self.plan["asof"] = DAYS[18]
        with self.assertRaisesRegex(ValueError,"wrong prepared"):
            self.run_day()
        with self.assertRaisesRegex(ValueError,"weekly"):
            prepare_day(self.data,self.week+self.week)

    def test_upstream_stop(self):
        for code in (1,2):
            with patch.object(app.subprocess,"run") as action:
                action.return_value.returncode = code
                with self.assertRaisesRegex(ValueError,"V189"):
                    app.verified()
                self.assertEqual(len(action.call_args.args[0]),2)

    def test_prefix(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            data = dict(self.data,source="retrospective")
            raw = json.dumps(data).encode()
            (base/"reconstruction.json").write_bytes(raw)
            plan = dict(days=DAYS[-2:],seed=sha256(raw).hexdigest())
            state = review(self.data,self.q,self.counters)["state"]
            payload = dict(agreed=True,state=state)
            parent = app.PLAN
            checked = dict(parent=parent,status="waiting",stages=[],next_day=DAY,next_stage="morning",
                           conditional=self.plan["guide"])
            with patch.object(app,"RAW",base/"raw"),patch.object(app,"FOLDER",base),patch.object(
                    app,"sources",return_value=(self.q,self.counters)):
                self.assertEqual(app.evidence(plan,checked)["pending"],self.plan)
                for kind in ("morning","close"):
                    folder = base/DAY/kind
                    folder.mkdir(parents=True)
                    if kind=="close":
                        shifted = dict(self.data["prior"],dates=DAYS[1:21])
                        payload = dict(prior=shifted,state=state)
                    row = dict(parent=parent,plan=app.PLAN,day=DAY,kind=kind,finished="synthetic",payload=payload)
                    body = json.dumps(row).encode()
                    (folder/"record.json").write_bytes(body)
                    parent = sha256(body).hexdigest()
                    checked["stages"].append(dict(day=DAY,stage=kind,finished="synthetic",review=[],
                        mode=state["mode"],targets=state["targets"],assessment="consistent_observation"))
                    checked.update(parent=parent)
                    if kind=="morning":
                        checked.update(next_stage="close")
                        self.assertNotIn("pending",app.evidence(plan,checked))
                    else:
                        checked.update(next_stage="morning",next_day=DAYS[-1],
                                       conditional=dict(day=DAYS[-1],assessment="carry",remaining_after=10))
                        self.assertFalse(app.evidence(plan,checked)["pending"]["queues"])
                checked["parent"] = "changed"
                with self.assertRaisesRegex(ValueError,"prefix"):
                    app.evidence(plan,checked)


if __name__=="__main__":
    unittest.main()
