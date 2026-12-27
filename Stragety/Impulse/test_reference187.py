# 离线合成核验 python Stragety/Impulse/test_reference187.py。见V187.md，无实盘入口。
from contextlib import closing
from copy import deepcopy
import json
import sqlite3
import unittest
from minute_checkpoint import advance
from order_journal import apply
import test_paired177 as fixture

DAYS = fixture.DAYS
NAMES = fixture.NAMES


class MinuteReference(unittest.TestCase):
    def setUp(self):
        self.case = fixture.PairedJournal()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.path = self.case.db

    def ready(self):
        self.case.roll(1)
        apply(self.path,DAYS[1],"minute",**fixture.tick(1,40))

    def bad(self,price,code=NAMES[0]):
        data = fixture.tick(1,41)
        data["quotes"][code]["reference"] = price
        return data

    def test_normal(self):
        self.ready()
        valid = apply(self.path,DAYS[1],"minute",**fixture.tick(1,41))
        self.assertEqual(valid["requests"][0],("41/600001","600001",1,400,10.1))
        self.assertEqual(len(valid["requests"]),5)

    def test_failed_batch_and_restart(self):
        self.ready()
        with self.assertRaisesRegex(ValueError,"minute reference conflict 600001"):
            apply(self.path,DAYS[1],"minute",**self.bad(9.1))
        state = self.case.inspect(1)
        self.assertIsNone(state["budget"])
        self.assertEqual(state["minute"],40)
        self.assertTrue(state["halt"])
        with self.assertRaisesRegex(ValueError,"unavailable"):
            apply(self.path,DAYS[1],"minute",**fixture.tick(1,41))
        self.assertFalse(self.case.inspect(1)["orders"])

    def test_minor_discrepancy_on_last_quote(self):
        self.ready()
        with self.assertRaisesRegex(ValueError,"600005"):
            apply(self.path,DAYS[1],"minute",**self.bad(10.01,NAMES[-1]))
        self.assertFalse(self.case.inspect(1)["orders"])

    def test_missing_quote_field(self):
        self.ready()
        data = fixture.tick(1,41)
        del data["quotes"][NAMES[2]]["reference"]
        with self.assertRaises(KeyError):
            apply(self.path,DAYS[1],"minute",**data)
        self.assertTrue(self.case.inspect(1)["halt"])

    def test_missing_morning_field(self):
        self.ready()
        state = self.case.inspect(1)
        for malformed in (None,[],[10.]*6):
            with self.assertRaisesRegex(ValueError,"morning reference"):
                advance(dict(state,morning_reference=malformed),fixture.CODES,"test",**fixture.tick(1,41))

    def test_old_holding(self):
        self.ready()
        state = self.case.inspect(1)
        state.update(opening=NAMES,positions=dict.fromkeys(NAMES,100),sellable=dict.fromkeys(NAMES,100),
                     targets=[],minute=39,remaining=0,mode="cash")
        snapshot = fixture.tick(1,40)
        valid,requests = advance(state,fixture.CODES,"ok",**snapshot)
        self.assertEqual(len(requests),5)
        self.assertTrue(all(item[2]==-1 for item in requests))
        snapshot["quotes"][NAMES[2]]["reference"] = 10.01
        with self.assertRaisesRegex(ValueError,"600003"):
            advance(state,fixture.CODES,"bad",**snapshot)
        self.assertFalse(state["orders"])

    def test_quote_and_fill_in_same_batch(self):
        self.ready()
        sent = apply(self.path,DAYS[1],"minute",**fixture.tick(1,41))["requests"]
        fill = (sent[0][0],"trade",100,"a",10.,6.)
        data = fixture.tick(1,42,[fill])
        data["quotes"][NAMES[1]]["reference"] = 10.01
        with self.assertRaisesRegex(ValueError,"600002"):
            apply(self.path,DAYS[1],"minute",**data)
        state = self.case.inspect(1)
        self.assertTrue(state["halt"])
        self.assertFalse(state["fills"])
        self.assertEqual(state["cash"],50000.)
        with closing(sqlite3.connect(self.path)) as db:
            entry = db.execute("SELECT command FROM events ORDER BY seq DESC LIMIT 1").fetchone()[0]
        self.assertEqual(json.loads(entry)["args"]["reports"][0]["args"],list(fill))

    def test_duplicate_changed_reference(self):
        self.ready()
        apply(self.path,DAYS[1],"minute",**fixture.tick(1,41))
        with self.assertRaisesRegex(ValueError,"conflicting minute"):
            apply(self.path,DAYS[1],"minute",**self.bad(9.1))
        self.assertEqual(len(self.case.inspect(1)["orders"]),5)

    def test_new_day_reference(self):
        self.case.third()
        apply(self.path,DAYS[3],"seal",**self.case.close(3,3.802))
        data = self.case.opening(4)
        for q in data["quotes"].values():
            q["reference"][2] = 9.98
        result = apply(self.path,DAYS[3],"roll",**data)
        state = result["state"]
        self.assertEqual(state["morning_reference"][2],9.98)
        old = fixture.tick(4,40)
        correct = deepcopy(old)
        correct["quotes"][NAMES[1]]["reference"] = 9.98
        apply(self.path,DAYS[4],"minute",**correct)
        with self.assertRaisesRegex(ValueError,"600002"):
            apply(self.path,DAYS[4],"minute",**fixture.tick(4,41))
        self.assertFalse(self.case.inspect(4)["orders"])


if __name__=="__main__":
    unittest.main()
