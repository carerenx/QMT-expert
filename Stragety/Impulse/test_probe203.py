"""Local fixtures for V203. No network traffic or real evaluation timestamps."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import Impulse_v203_probe as app
from counter_quote_core import instant
from pretrade_quote_core import bind,check_clock,differences,digest,encode,evaluate,universe,window

DAY = app.DAYS[0]
CODES = app.CODES
STAMP = instant(DAY,39)+timedelta(seconds=21)


def body(c):
    key = ("sh" if c[0] in "56" else "sz")+c
    rows = [instant(DAY,i).strftime("%H%M")+f" 10.00 {100*i} {100000*i}" for i in range(41)]
    minute = dict(date=DAY.replace("-",""),prec="10",data=rows)
    return dict(code=0,data={key:dict(data=[minute])})


class Probe(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.chain = Path(tmp.name)/"chain"
        self.out = Path(tmp.name)/"archive"
        self.folder = self.out/DAY/"39"
        self.morning = self.chain/DAY/"morning"
        self.morning.mkdir(parents=True)
        self.state = dict(mode="cash",targets=[],carried=False,remaining=0)
        self.row = encode(dict(plan=app.PLAN,kind="morning",day=DAY,payload=dict(agreed=True,state=self.state)))
        (self.morning/"record.json").write_bytes(self.row)
        lists = dict(dip=dict(order=CODES[1:]),jump=dict(order=CODES[1:][::-1]))
        self.item = dict(day=DAY,observed=self.state,prepared=dict(queues=dict(turnover=lists,upper=lists)))
        self.status = dict(history=[self.item],status="waiting",read_only=True,orders_allowed=False,
                           next_day=DAY,next_stage="close",parent=digest(self.row))
        q = dict(reference=[10]*106,close=[10]*106,volume=[10000]*106)
        self.pair = dict(minute=q,five=deepcopy(q))
        self.counter = {c:dict(old_ok=True) for c in CODES}
        for attr,value in (("CHAIN",self.chain),("OUT",self.out),("now",lambda:STAMP),("verified",lambda:self.status),
                           ("morning_sources",lambda *_:(self.pair,self.counter))):
            ctx = patch.object(app,attr,value)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.context = app.prepare(self.status,DAY,39,app.pin(),True)
        for c in self.context["scope"]["codes"]:
            (self.morning/(c+"_minute.json")).write_bytes(encode(body(c)))

    def mock_fetch(self,folder,day,t,c):
        data = encode(body(c))
        (folder/(c+"_minute.json")).write_bytes(data)
        return dict(code=c,sha256=digest(data),url=app.sources(c)["minute"],start=STAMP.isoformat(),end=STAMP.isoformat())

    def collect(self):
        with patch.object(app,"fetch",self.mock_fetch):
            return app.run(True)["captured"]

    def test_clock(self):
        self.assertIsNone(app.current(instant(DAY,40)))
        self.assertEqual(app.current(instant(DAY,38)),(DAY,38))
        self.assertFalse(window(DAY,39,instant(DAY,38)))
        self.assertFalse(window(DAY,39,instant(DAY,40)))
        self.assertFalse(window(DAY,39,instant(DAY,39).replace(tzinfo=None)))
        with patch.object(app,"now",lambda:instant(DAY,40)),patch.object(app,"verified") as verification:
            with self.assertRaises(ValueError):
                app.run(True)
            verification.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_conditions(self):
        scope = self.context["scope"]
        self.assertEqual(len(scope["codes"]),11)
        self.assertTrue(scope["diagnostic"])
        self.assertFalse(scope["targets"])
        self.pair["five"]["close"][1] = 0
        with self.assertRaises(ValueError):
            universe(self.item,self.pair,self.counter)
        self.state.update(mode="dip",targets=CODES[1:6])
        actual = universe(self.item,self.pair,self.counter)
        self.assertFalse(actual["diagnostic"])
        self.assertEqual(actual["codes"],CODES[:6])

    def test_verify_parent_and_stage(self):
        for change in (dict(parent="wrong"),dict(next_stage="morning"),dict(orders_allowed=True),
                       dict(read_only=False),dict(history=[]),dict(status="missed")):
            with self.assertRaises(ValueError):
                bind(dict(self.status,**change),DAY,self.row,live=True)

    def test_no_retry(self):
        with patch.object(app,"fetch",side_effect=TimeoutError) as task:
            with self.assertRaises(ValueError):
                app.run(True)
            self.assertEqual(task.call_count,11)
            with self.assertRaises(ValueError):
                app.run(True)
            self.assertEqual(task.call_count,11)
        self.assertFalse((self.folder/"record.json").exists())

    def test_close_and_recheck(self):
        record = self.collect()
        with self.assertRaises(ValueError):
            app.run(True)
        verified = app.run(False)["items"][0]
        self.assertEqual(verified["record"],record)
        self.assertNotIn("differences",verified)
        self.assertEqual(len(differences(record,self.morning)),22)
        revised = body(CODES[1])
        rows = next(iter(revised["data"].values()))["data"][0]["data"]
        rows[39] = "1009 10.01 3899 3899000"
        (self.morning/(CODES[1]+"_minute.json")).write_bytes(encode(revised))
        changed = [r for r in differences(record,self.morning) if r["changed"]]
        self.assertEqual(len(changed),1)
        self.assertEqual(changed[0]["age"],2)
        self.assertEqual(changed[0]["changed"],["close","volume","turnover","lots","buy","sell"])
        with self.assertRaises(ValueError):
            check_clock(dict(record,finished=instant(DAY,40).isoformat()))
        rows[30] = "1000 10.01 3000 3000000"
        (self.morning/(CODES[1]+"_minute.json")).write_bytes(encode(revised))
        with self.assertRaisesRegex(ValueError,"morning changed"):
            app.run(False)

    def test_timing_and_content(self):
        self.collect()
        manifest = self.folder/"requests.jsonl"
        raw = manifest.read_bytes()
        records = [json.loads(r) for r in raw.splitlines()]
        records[-1]["end"] = instant(DAY,40).isoformat()
        manifest.write_bytes(b"\n".join(map(encode,records)))
        with self.assertRaisesRegex(ValueError,"late"):
            evaluate(self.folder,self.morning,self.context)
        manifest.write_bytes(raw)
        (self.folder/"510300_minute.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"changed raw"):
            app.run(False)
