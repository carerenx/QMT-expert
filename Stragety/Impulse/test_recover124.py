# 离线测试 python Stragety/Impulse/test_recover124.py。见 V124.md。
from datetime import datetime
import unittest
from Impulse_v124_recover import CODES,DAYS,FOLDER,extract,read,reconcile,window


class Recovery(unittest.TestCase):
    def test_cutoff(self):
        close = datetime.fromisoformat("2026-12-21T16:01:00+08:00")
        for time,valid in (("10:01:59",False),("10:02:00",True),("10:04:59",True),("10:05:00",False)):
            arrival = datetime.fromisoformat("2026-12-22T"+time+"+08:00")
            self.assertEqual(window(DAYS[0],DAYS[1],close,arrival),valid)
        self.assertFalse(window(DAYS[0],DAYS[1],close,arrival.replace(day=26,minute=3)))
        with self.assertRaises(ValueError):
            window(DAYS[0],DAYS[2],close,arrival)

    def test_conflict(self):
        pairs = {c:("a","b") for c in CODES}
        reconcile(pairs,{("510300","minute"):"a"})
        with self.assertRaisesRegex(ValueError,"conflict"):
            reconcile(pairs,{("510300","five"):"other"})
        del pairs["510300"]
        with self.assertRaisesRegex(ValueError,"partial"):
            reconcile(pairs,{})

    def test_ignore_later_values(self):
        minute = read(FOLDER/"510300_minute.json")
        five = read(FOLDER/"510300_five.json")
        def get():
            return extract(DAYS[0],"510300",minute,five)
        expected = get()
        ticks = minute["data"]["sh510300"]["data"]
        prior = next(x for x in ticks if x["date"]=="20261221")
        prior["data"][31] = "1001 999 999 999"
        minute["data"]["sh510300"]["data"] = [prior]
        five[:] = [x for x in five if x["day"]==DAYS[0]+" 10:00:00"]
        self.assertEqual(get(),expected)
        five.append(five[0])
        with self.assertRaises(ValueError):
            get()
        five.clear()
        with self.assertRaises(ValueError):
            get()


if __name__=="__main__":
    unittest.main()
