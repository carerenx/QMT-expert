# 离线合成核验 python Stragety/Impulse/test_watch189.py。临时资料不属于真实观察，见V189.md。
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pandas as pd
import Impulse_v189_watch as watch
from observation_core import VERSION
from rolling_core import bounded
from watch_review_core import preview,review,direction

CODES = ["510300","600001","600002","600003","600004","600005","600006"]
DATES = pd.bdate_range("2026-11-30",periods=24).strftime("%Y-%m-%d").tolist()
PLAN = DATES[-4:]


def start():
    prices = [4.]+[10.]*6
    prior = dict(codes=CODES,dates=DATES[:20],close=[prices]*20,reference=[prices]*20,
                 turnover=[[2e8]*7]*20,upper=[[2e8]*7]*20)
    state = dict(mode="cash",codes=CODES,version=VERSION,targets=[],date=DATES[19],remaining=0)
    return dict(codes=CODES,prior=prior,state=state,sessions=DATES[:21])


def mock(day,ref,px,other):
    stamp = day+"T10:00:00+08:00"
    minute = dict(codes=CODES,bar_times=[stamp]*7,time=stamp,complete=True,close=[px]+[10.]*6,
                  volume=[30000]*7,reference=[ref]+[10.]*6)
    five = deepcopy(minute)
    five["close"][0] = other
    counters = {c:dict(one=30000,old_ok=True) for c in CODES}
    return dict(minute=minute,five=five),counters


class Watch(unittest.TestCase):
    def setUp(self):
        self.data = start()
        self.quotes,self.counters = mock(PLAN[0],4.,3.8,3.801)

    def test_boundary_exact(self):
        self.assertEqual(direction("3.84",(3.84,4.10)),"cash")
        self.assertEqual(direction("4.10",(3.84,4.10)),"cash")

    def test_original_rounding_stops(self):
        guide = preview(self.data)
        self.assertIn("3.840",guide["review_prices"])
        self.assertEqual(guide["examples"]["3.840"],"needs_review")
        q,counters = mock(PLAN[0],4.,3.84,3.84)
        with self.assertRaisesRegex(ValueError,"observed ETF rounding conflict"):
            review(self.data,q,counters)

    def test_conflict(self):
        self.quotes["five"]["close"][0] = 4.
        with self.assertRaisesRegex(ValueError,"sources disagree"):
            review(self.data,self.quotes,self.counters)

    def test_bad_amount(self):
        self.counters["600002"]["old_ok"] = False
        self.assertEqual(review(self.data,self.quotes,self.counters)["review"],["600002"])

    def test_wrong_reference(self):
        for q in self.quotes.values():
            q["reference"][2] = 9.98
        with self.assertRaisesRegex(ValueError,"changed reference"):
            review(self.data,self.quotes,self.counters)

    def test_expired_date(self):
        self.data["sessions"][-1] = DATES[19]
        with self.assertRaisesRegex(ValueError,"date"):
            preview(self.data)

    def test_benchmark_missing(self):
        self.counters["510300"]["one"] = 0
        for q in self.quotes.values():
            q["volume"][0] = 0
        with self.assertRaisesRegex(ValueError,"ETF volume"):
            review(self.data,self.quotes,self.counters)

    def test_carry_missing_volume(self):
        self.data["state"].update(mode="jump",remaining=2,targets=CODES[1:6])
        self.assertEqual(preview(self.data)["assessment"],"carry")
        self.counters["600001"]["one"] = 0
        for q in self.quotes.values():
            q["volume"][1] = 0
        result = review(self.data,self.quotes,self.counters)
        self.assertEqual(result["review"],["600001"])
        self.assertEqual(result["state"]["mode"],"jump")

    def test_window(self):
        for stamp,status in (("10:01:59","waiting"),("10:02:00","not_captured"),("10:05:00","missed")):
            now = datetime.fromisoformat(PLAN[0]+"T"+stamp+"+08:00")
            self.assertEqual(watch.clock_status(PLAN[0],"morning",now),status)

    def segment(self,third):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = dict(self.data,source="retrospective")
            raw = json.dumps(seed).encode()
            (root/"reconstruction.json").write_bytes(raw)
            config = dict(seed=sha256(raw).hexdigest(),days=PLAN)
            parent = watch.PIN
            archive = {}
            lines = []
            prior = seed["prior"]
            state = seed["state"]
            for i,day in enumerate(PLAN):
                ref = prior["close"][-1][0]
                quotes,counters = mock(day,ref,3.8,3.801)
                archive[day] = quotes,counters
                inputs = dict(prior=prior,state=state,codes=CODES,sessions=prior["dates"]+[day])
                state = bounded(**inputs,quote=quotes["minute"])[0]["state"]
                for stage,stamp in (("morning","10:03"),("close","16:30")):
                    if stage=="morning":
                        payload = dict(state=state,agreed=True)
                    else:
                        old = prior
                        prior = dict(codes=CODES,dates=old["dates"][1:]+[day])
                        for name in ("close","reference","turnover","upper"):
                            prior[name] = old[name][1:]+[old[name][-1].copy()]
                        prior["reference"][-1][0] = ref
                        prior["close"][-1][0] = third if i==2 else 3.8
                        payload = dict(prior=prior,state=state,codes=CODES)
                    finished = day+"T"+stamp+":00+08:00"
                    record = dict(day=day,kind=stage,parent=parent,plan=watch.PIN,finished=finished,payload=payload)
                    value = json.dumps(record).encode()
                    folder = root/day/stage
                    folder.mkdir(parents=True)
                    (folder/"record.json").write_bytes(value)
                    parent = sha256(value).hexdigest()
                    lines.append(" ".join([day,stage,finished,parent]))
            with patch.object(watch,"RAW",root/"raw"),patch.object(watch,"FOLDER",root),patch.object(
                    watch,"CODES",CODES),patch.object(watch,"sources",side_effect=lambda p,d,c:archive[d]):
                return watch.segment(config,lines,datetime.fromisoformat(PLAN[-1]+"T17:00:00+08:00"))

    def test_three_closes(self):
        result = self.segment(3.802)
        self.assertEqual(result["status"],"end_of_segment")
        self.assertEqual([r["confirmation"] for r in result["stages"] if "confirmation" in r],
                         ["incomplete","incomplete",True])

    def test_three_closes_conflict(self):
        with self.assertRaisesRegex(ValueError,"confirmation conflict"):
            self.segment(3.801)


if __name__=="__main__":
    unittest.main()
