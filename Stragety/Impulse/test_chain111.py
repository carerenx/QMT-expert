# 离线核验 python Stragety/Impulse/test_chain111.py。历史快照和临时目录，见 V111.md。
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch
import json
import Impulse_v111_chain as chain
from quotes94 import RAW
from verify106 import MORNING
from close_chain import roll,same_daily
from Impulse_v98_forward import build,DAY


class Chain(unittest.TestCase):
    def test_padding(self):
        original = ["2026-12-21","4.1","4.0","4.2","3.9","123"]
        padded = [original[0]]+[x+"0" if "." in x else x+".000" for x in original[1:]]
        self.assertTrue(same_daily(original,padded))
        for i in range(6):
            changed = list(padded)
            changed[i] = "4.000001"
            self.assertFalse(same_daily(original,changed))
        self.assertFalse(same_daily(original+[{"cash":1}],padded+[{"cash":2}]))

    def test_window(self):
        self.assertIn(("2026-12-28","morning"),chain.STEPS)
        self.assertEqual(chain.DAYS[chain.DAYS.index("2026-12-25")+1],"2026-12-28")
        for kind,stamp,expected in [("morning","10:02:00",True),("morning","10:05:00",False),
                                     ("close","15:59:59",False),("close","16:00:00",True),("close","23:00:00",False)]:
            self.assertEqual(chain.allowed(("2026-12-23",kind),datetime.fromisoformat("2026-12-23T"+stamp+"+08:00")),expected)

    def test_replay(self):
        data = build(DAY)
        data["prior"]["upper"] = data["prior"]["turnover"]
        result = json.loads((MORNING/"result.json").read_bytes())
        result["state"] = result["minute"]["state"]
        payload = roll(data,result,RAW,MORNING,chain.CLOSE)
        reference = json.loads((chain.CLOSE/"next.json").read_bytes())
        for k in ("dates","reference","close"):
            self.assertEqual(payload["prior"][k],reference["prior"][k])
        self.assertEqual(payload["prior"]["turnover"][-1],reference["prior"]["turnover"][-1])
        self.assertEqual(payload["state"],reference["state"])
        self.assertEqual(payload["revisions"],[[0,0,0],[9,15,15],[80,106,106]])

    def test_gap(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chain,"OUT",chain.Path(tmp)), patch.object(chain,"verify"):
            (chain.OUT/"2026-12-23"/"morning").mkdir(parents=True)
            for capture in (False,True):
                with self.assertRaisesRegex(ValueError,"skipped"):
                    chain.run(capture)

    def test_record(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(chain,"jobs",return_value={"a":"u"}):
            folder = chain.Path(tmp)
            step = chain.STEPS[0]
            (folder/"parent.txt").write_bytes(b"seed")
            (folder/"a").write_bytes(b"test")
            record = dict(name="a",url="u",start="2026-12-22T16:01:00+08:00",
                          end="2026-12-22T16:02:00+08:00",sha256=chain.digest(b"test"))
            ledger = folder/"requests.jsonl"
            ledger.write_bytes(chain.encode(record))
            chain.check(step,folder,"seed")
            with self.assertRaisesRegex(ValueError,"previous stage"):
                chain.check(step,folder,"wrong")
            (folder/"a").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"response changed"):
                chain.check(step,folder,"seed")
            ledger.write_bytes(chain.encode(dict(record,end="2026-12-22T23:00:00+08:00")))
            with self.assertRaisesRegex(ValueError,"late"):
                chain.check(step,folder,"seed")


if __name__=="__main__":
    unittest.main()
