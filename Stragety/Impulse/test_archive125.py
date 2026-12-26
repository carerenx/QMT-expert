# 离线演练 python Stragety/Impulse/test_archive125.py。临时目录，禁止外部联网，见 V125.md。
from datetime import datetime
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import archive125 as s
from archive_core import timings
from verify106 import CLOSE
from verify110 import FOLDER


class Archive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.clock = datetime.fromisoformat("2026-12-21T16:10:00+08:00")
        self.step = ("2026-12-21","close")
        for name,value in dict(OUT=self.root/"v125",CHAIN=self.root/"v116",
                               DAYS=["2026-12-21","2026-12-22"],now=lambda:self.clock).items():
            ctx = patch.object(s,name,value)
            ctx.start()
            self.addCleanup(ctx.stop)
        self.urls = {url:n for n,url in s.jobs("close").items()}

    def response(self,url,timeout):
        name = self.urls[url]
        folder = FOLDER if name.endswith("_five.json") else CLOSE
        return io.BytesIO((folder/name).read_bytes())

    def test_full_close(self):
        timings(CLOSE)
        timings(FOLDER)
        with patch.object(s.urllib.request,"urlopen",side_effect=self.response) as mock:
            self.assertEqual(s.collect(self.step,"missed"),424)
            with self.assertRaises(FileExistsError):
                s.collect(self.step,"missed")
            self.assertEqual(mock.call_count,424)
        self.assertFalse(s.CHAIN.exists())
        path = s.OUT/self.step[0]/self.step[1]
        self.assertFalse((path/"record.json").exists())
        (path/"510300_minute.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError,"body changed"):
            s.check(self.step)

    def test_partial_preserved(self):
        subset = dict(list(s.jobs("close").items())[:4])
        def fail(url,timeout):
            if "scale=5" in url:
                raise TimeoutError()
            return self.response(url,timeout)
        with patch.object(s,"jobs",return_value=subset),patch.object(s.urllib.request,"urlopen",side_effect=fail):
            with self.assertRaisesRegex(ValueError,"failed request"):
                s.collect(self.step,"chain_error")
        path = s.OUT/self.step[0]/self.step[1]
        self.assertEqual(len((path/"requests.jsonl").read_bytes().splitlines()),4)
        self.assertTrue((path/"510300_minute.json").exists())

    def test_routes(self):
        m = s.STEPS[0]
        c = s.STEPS[1]
        text = "next 2026-12-28 morning parent abc"
        self.assertEqual(s.classify(m,0,text),"normal")
        self.assertEqual(s.classify(c,0,text),"missed")
        self.assertEqual(s.classify(c,1,""),"chain_error")
        self.assertEqual(s.classify(m,1,""),"stop")
        self.assertEqual(s.classify(c,0,"bad"),"stop")
        (s.CHAIN/c[0]/c[1]).mkdir(parents=True)
        self.assertEqual(s.classify(c,1,""),"already_started")

    def test_independent_checks(self):
        for day,kind in s.STEPS[:2]:
            (s.OUT/day/kind).mkdir(parents=True)
        with patch.object(s,"check",side_effect=[ValueError("missing"),424]) as check:
            with self.assertRaisesRegex(ValueError,"missing"):
                s.run()
            self.assertEqual(check.call_count,2)

    def test_dispatch(self):
        days = sorted({step[0] for step in s.STEPS})
        self.clock = self.clock.replace(day=28,hour=10,minute=2)
        with patch.object(s,"DAYS",days),patch.object(s.subprocess,"run") as run,patch.object(s,"collect") as collect:
            run.return_value.returncode = 0
            run.return_value.stdout = b"next 2026-12-28 morning parent abc"
            s.run(True)
            self.assertEqual(run.call_count,2)
            self.assertEqual(run.call_args.args[0][-1],"capture")
            collect.assert_not_called()
            self.clock = self.clock.replace(hour=16)
            s.run(True)
            collect.assert_called_once_with(s.STEPS[1],"missed")
            self.assertEqual(run.call_count,3)

    def test_window(self):
        self.clock = self.clock.replace(hour=10,minute=5)
        with patch.object(s.subprocess,"run") as mock:
            with self.assertRaisesRegex(ValueError,"outside"):
                s.run(True)
            mock.assert_not_called()


if __name__=="__main__":
    unittest.main()
