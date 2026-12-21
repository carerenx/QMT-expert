# 离线合成和历史测试 python Stragety/Impulse/test_next107.py。无外部请求，见 V107.md。
from datetime import datetime
import io
import json
import tempfile
import unittest
from unittest.mock import patch
import Impulse_v107_next as s
from paired_core import decide
from verify106 import MORNING,CLOSE


class Next(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((CLOSE/"next.json").read_bytes())
        self.reference = dict(zip(s.CODES,self.data["prior"]["close"][-1]))
        self.prices = [4.065,4.065]

    def read(self,c,k):
        ref = self.reference[c]
        a,b = self.prices if c=="510300" else (ref,ref)
        if k=="five":
            return [dict(day=s.DAY+" 10:00:00",close=b,low=min(a,b),high=max(a,b),volume=100)]
        symbol = ("sh" if c[0] in "56" else "sz")+c
        ticks = [f"{t:04} {a} {t} {t}" for t in [*range(930,960),1000]]+["1001","1002"]
        return dict(code=0,data={symbol:dict(data=[dict(date="20261222",prec=ref,data=ticks)])})

    def test_boundaries(self):
        for price,mode in [(3.924,"dip"),(3.925,"cash"),(4.170,"cash"),(4.171,"jump")]:
            self.prices = [price,price]
            r = decide(self.data,self.read)
            self.assertEqual(r["state"]["mode"],mode)
            self.assertEqual(len(r["state"]["targets"]),0 if mode=="cash" else 5)

    def test_conflict(self):
        self.prices = [4.170,4.171]
        r = decide(self.data,self.read)
        self.assertFalse(r["agreed"])
        self.assertIsNone(r["state"])

    def test_marker(self):
        def partial(c,k):
            row = self.read(c,k)
            if k=="minute" and c=="510300":
                row["data"]["sh510300"]["data"][0]["data"].pop()
            return row
        with self.assertRaisesRegex(ValueError,"10:02"):
            decide(self.data,partial)

    def test_first_day(self):
        from Impulse_v98_forward import build,DAY
        seed = build(DAY)
        seed["prior"]["upper"] = seed["prior"]["turnover"]
        result = decide(seed,lambda c,k:json.loads((MORNING/f"{c}_{k}.json").read_bytes()))
        expected = json.loads((MORNING/"result.json").read_bytes())
        for k in ("minute","five"):
            self.assertEqual(result["diagnostics"][k]["low"],expected[k])

    def test_capture(self):
        jobs = {s.sources(c)[k]:(c,k) for c in s.CODES for k in ("minute","five")}
        def fixture(url,timeout):
            return io.BytesIO(json.dumps(self.read(*jobs[url])).encode())
        stamp = datetime.fromisoformat(s.DAY+"T10:02:10+08:00")
        with tempfile.TemporaryDirectory() as tmp, patch.object(s,"OUT",s.Path(tmp)/s.DAY), patch.object(
                s,"now",return_value=stamp), patch.object(s.urllib.request,"urlopen",side_effect=fixture), patch.object(
                s,"audit",return_value=self.data):
            s.run("capture")
            s.run("verify")
            with self.assertRaises(FileExistsError):
                s.run("capture")
            (s.OUT/"510300_minute.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError,"changed snapshot"):
                s.run("verify")

    def test_deadline(self):
        for minute,passed in [(1,False),(2,True),(4,True),(5,False)]:
            self.assertEqual(s.window(datetime.fromisoformat(s.DAY+f"T10:0{minute}:00+08:00")),passed)


if __name__=="__main__":
    unittest.main()
