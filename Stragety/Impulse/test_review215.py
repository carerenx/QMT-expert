"""Offline synthetic pairs for V215. No real observation or account access."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import Impulse_v215_review as app
from budget_observation_core import morning,night
from pretrade_quote_core import digest,encode
from test_queue200 import fake,DAY
from watch_queue_core import initial,prepare_day,explain


class Review(unittest.TestCase):
    def setUp(self):
        self.data,self.pair,counters = fake()
        self.prior = self.data["prior"]
        self.state = self.data["state"]
        self.plan = prepare_day(self.data,initial(self.prior))
        self.obs = explain(self.data,self.plan,self.pair,counters)
        self.names = self.obs["targets"]
        self.first = self.names[0]
        self.entries = {}
        scope = dict(mode="dip",targets=self.names,carried=False,diagnostic=False)
        for t in (38,39):
            ctx = dict(parent="parent",day=DAY,index=t,scope=scope.copy())
            quotes = {}
            for c in self.names:
                quotes[c] = dict(samples=[dict(label=str(970+j),close="10",reference="10",volume=20000)
                                          for j in (t-1,t)])
            self.entries[t] = dict(context=ctx,quotes=quotes)

    def run_day(self):
        return morning(self.state,self.obs,"parent",self.pair,self.entries)

    def test_no_signal_or_old_state(self):
        self.assertEqual(night(self.plan,self.prior,self.state)["asof"],self.state["date"])
        self.obs.update(mode="cash",targets=[])
        self.assertEqual(self.run_day(),dict(day=DAY,status="no_signal"))
        self.state.update(remaining=1)
        self.assertEqual(night(self.plan,self.prior,self.state)["status"],"prior_targets_or_clock")
        self.assertNotIn("point",self.run_day())

    def test_no_join(self):
        self.entries[38]["context"]["parent"] = "changed"
        with self.assertRaisesRegex(ValueError,"unrelated"):
            self.run_day()
        self.entries.pop(38)
        self.assertEqual(self.run_day()["probe"],dict(status="incomplete",available=[39]))

    def test_mismatch(self):
        self.entries[39]["quotes"][self.first]["samples"][1]["reference"] = "11"
        with self.assertRaisesRegex(ValueError,"invalid probe"):
            self.run_day()
        self.pair["five"]["reference"][11] = 11.
        with self.assertRaisesRegex(ValueError,"reference mismatch"):
            self.run_day()

    def test_independent_volumes(self):
        self.assertEqual(self.run_day()["probe"]["checks"][2]["status"],"within_snapshot_budget_only")
        self.entries[38]["quotes"][self.first]["samples"][1]["volume"] = 0
        self.assertEqual(self.run_day()["probe"]["checks"][2]["status"],"earlier_volume_review")
        quotes = self.entries[39]["quotes"][self.first]["samples"]
        quotes[0].update(volume=9999)
        quotes[1].update(volume=0)
        checks = self.run_day()["probe"]["checks"]
        self.assertEqual(checks[2]["status"],"zero_volume_review")
        self.assertEqual(checks[3]["status"],"capacity_review")

    def test_expensive(self):
        for c in self.names:
            i = app.CODES.index(c)
            for q in self.pair.values():
                q["reference"][i] = 60.
                q["close"][i] = 60.
            for e in self.entries.values():
                for r in e["quotes"][c]["samples"]:
                    r.update(close="60",reference="60")
        day = self.run_day()
        self.assertTrue(day["ceiling"]["total_check"])
        self.assertEqual(day["probe"]["checks"][2]["status"],"budget_review")

    def test_bind_to_verified_history(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            raw = json.dumps(self.data).encode()
            (base/"reconstruction.json").write_bytes(raw)
            queue = dict(seed=digest(raw),status="waiting",parent=app.PLAN,history=[])
            with patch.object(app,"RAW",base/"raw"),patch.object(app,"CHAIN",base),patch.object(
                    app,"sources",return_value=(self.pair,None)):
                with self.assertRaisesRegex(ValueError,"without morning"):
                    app.review(queue,{DAY:self.entries})
                folder = base/DAY/"morning"
                folder.mkdir(parents=True)
                record = encode(dict(parent=app.PLAN))
                (folder/"record.json").write_bytes(record)
                queue["history"].append(dict(day=DAY,observed=self.obs))
                with self.assertRaisesRegex(ValueError,"changed observation"):
                    app.review(queue,{})
                queue["parent"] = digest(record)
                result = app.review(queue,{})
                self.assertFalse(result["orders_allowed"])
                self.assertEqual(result["history"][0]["probe"]["status"],"incomplete")


if __name__=="__main__":
    unittest.main()
