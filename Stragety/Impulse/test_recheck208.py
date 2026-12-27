"""Synthetic V203 record pairs, separated from production observations."""
from counter_quote_core import instant
import unittest
from unittest.mock import patch
import Impulse_v208_recheck as app
from paired_journal_core import COLUMNS
from pretrade_quote_core import universe,digest,encode
from test_queue200 import fake,DAY
from watch_queue_core import initial,prepare_day,explain


class Recheck(unittest.TestCase):
    def setUp(self):
        data,pair,counters = fake()
        self.assertEqual(DAY,app.DAYS[0])
        for q in pair.values():
            q["close"] = q["reference"].copy()
        prior = data["prior"]
        bars = [dict(day=d,minute=240,codes=app.CODES,**{k:prior[k][i] for k in COLUMNS})
                for i,d in enumerate(prior["dates"])]
        self.history = (data["state"],bars,pair)
        self.quotes = pair
        self.counters = counters
        plan = prepare_day(data,initial(prior))
        self.item = dict(prepared=plan,observed=explain(data,plan,pair,counters))
        p = patch.object(app,"history",return_value=self.history)
        p.start()
        self.addCleanup(p.stop)

    def entries(self):
        scope = universe(self.item,self.quotes,self.counters)
        entries = []
        for t in app.STEPS:
            context = dict(day=DAY,index=t,parent="synthetic",plan=app.PROBE,scope=scope)
            quotes = {}
            diff = []
            for code in scope["codes"]:
                samples = []
                for j in (t-1,t):
                    px = "4.00" if code=="510300" else "10.00"
                    early = dict(label=instant(DAY,j).strftime("%H%M"),volume=20000,turnover="200000",close=px,reference=px)
                    samples.append(early)
                    diff.append(dict(early=early,final=early.copy(),code=code,age=t+2-j))
                quotes[code] = dict(samples=samples)
            record = dict(context=context,quotes=quotes)
            entries.append(dict(day=DAY,index=t,record=record,sha256=digest(encode(record)),differences=diff))
        return entries

    def test_conditional(self):
        items = self.entries()
        sample = next(r for r in items[1]["differences"] if r["age"]==2 and r["code"]!="510300")
        sample["final"]["volume"] = 9900
        result = app.check(DAY,app.stages(items)[DAY])
        self.assertEqual(result["observed_submissions"],0)
        self.assertEqual(len(result["checks"]),4)
        self.assertTrue(all(r["conditional"] for r in result["checks"]))
        self.assertTrue(any(r["changed_qty"] for r in result["checks"] if r["age"]==2))
        self.assertTrue(all(not r["changed_qty"] for r in result["checks"] if r["age"]==3))

    def test_observed(self):
        for q in self.quotes.values():
            q["close"][0] = 3.8
        selected = universe(self.item,self.quotes,self.counters)["groups"]["dip"]
        self.item["observed"].update(mode="dip",targets=selected)
        rows = self.entries()
        for entry in rows:
            del entry["differences"]
        result = app.check(DAY,app.stages(rows)[DAY])
        self.assertEqual(result["status"],"await_close")
        self.assertEqual(len(result["checks"]),2)
        self.assertFalse(any(r["conditional"] for r in result["checks"]))

    def test_missing_or_changed(self):
        items = self.entries()
        self.assertEqual(app.check(DAY,app.stages(items[:1])[DAY])["status"],"incomplete")
        with self.assertRaises(ValueError):
            app.stages(items+items)
        context = items[0]["record"]["context"]
        context["parent"] = "different"
        with self.assertRaisesRegex(ValueError,"bad stage"):
            app.stages(items)
        items[0]["sha256"] = digest(encode(items[0]["record"]))
        with self.assertRaisesRegex(ValueError,"unrelated"):
            app.check(DAY,app.stages(items)[DAY])

    def test_standby(self):
        rows = app.stages(self.entries())[DAY]
        self.history[0]["remaining"] = 1
        self.assertEqual(app.check(DAY,rows)["status"],"not_fresh_cash")
