# 离线测试 python Stragety/Impulse/test_forward98.py。模拟输入仅存临时目录，见 V98.md。
import io
import tempfile
import unittest
from unittest.mock import patch
import Impulse_v98_forward as f


class Forward(unittest.TestCase):
    def test_window(self):
        for stamp, ok in [("2026-12-21T10:00:59+08:00",False),("2026-12-21T10:01:00+08:00",True),
                          ("2026-12-21T10:04:59+08:00",True),("2026-12-21T10:05:00+08:00",False),
                          ("2026-12-22T10:02:00+08:00",False),("2026-12-21T10:02:00+00:00",False)]:
            self.assertEqual(f.in_window(f.datetime.fromisoformat(stamp)),ok)

    def test_missing(self):
        with self.assertRaises(ValueError):
            f.parse("510300",f.DAY,dict(code=0,data={"sh510300":{"data":[]}}),[])

    def test_bar(self):
        row = dict(date="20261221",prec=4,data=[f"{t:04} 4 {t} {t}" for t in [*range(930,960),1000,1001]])
        raw = dict(code=0,data={"sh510300":{"data":[row]}})
        bar = dict(day=f.DAY+" 10:00:00",volume=1,low=3,high=5,close=4)
        for others in ([],[bar,bar],[dict(bar,high=3.9)]):
            with self.assertRaises(ValueError):
                f.parse("510300",f.DAY,raw,others)
        row["data"].pop()
        with self.assertRaises(ValueError):
            f.parse("510300",f.DAY,raw,[bar])

    def test_frozen_boundaries(self):
        data = f.build(f.DAY)
        stamp = f.DAY+"T10:00:00+08:00"
        ref = data["prior"]["close"][-1]
        for px,mode in [(3.900,"dip"),(3.901,"cash"),(4.172,"cash"),(4.173,"jump")]:
            quote = dict(time=stamp,bar_times=[stamp]*106,codes=f.CODES,complete=True,
                         reference=ref,volume=[100]*106,close=[px]+ref[1:])
            self.assertEqual(f.observe(**data,quote=quote)["state"]["mode"],mode)

    def test_capture(self):
        data = f.build(f.DAY)
        urls = {f.sources(c)[k]:(i,c,k) for i,c in enumerate(f.CODES) for k in f.KINDS}
        def fixture(url,timeout):
            i,c,k = urls[url]
            px = data["prior"]["close"][-1][i]
            if k=="minute":
                sym = ("sh" if c.startswith(("5","6")) else "sz")+c
                ticks = [f"{t:04} {px} {t} {t}" for t in [*range(930,960),1000,1001]]
                row = dict(date="20261221",prec=px,data=ticks)
                payload = dict(code=0,data={sym:{"data":[row]}})
            else:
                payload = [dict(day=f.DAY+" 10:00:00",volume=1,low=px,high=px,close=px)]
            return io.BytesIO(f.json.dumps(payload).encode())
        stamp = f.datetime.fromisoformat("2026-12-21T10:02:00+08:00")
        with tempfile.TemporaryDirectory() as tmp, patch.object(f,"OUT",f.Path(tmp)), patch.object(
                f,"now",return_value=stamp), patch.object(f.urllib.request,"urlopen",side_effect=fixture):
            f.capture(data)
            folder = f.OUT/f.DAY
            result = f.json.loads((folder/"result.json").read_bytes())
            self.assertTrue(result["agreed"])
            self.assertEqual(result["equal_prices"],106)
            with self.assertRaises(FileExistsError):
                f.capture(data)
            data["prior"]["close"][-1][0] += .01
            with self.assertRaisesRegex(ValueError,"reference changed"):
                f.evaluate(data,folder)


if __name__=="__main__":
    unittest.main()
