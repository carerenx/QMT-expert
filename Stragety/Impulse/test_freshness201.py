"""Offline tests for the public minute-counter reader."""
from decimal import Decimal
import unittest
from counter_quote_core import instant,select,snap,limits


class Quotes(unittest.TestCase):
    day = "2026-12-21"

    def setUp(self):
        self.record = dict(prec="10.00",date="20261221",
                           data=["0930 10.0 234 234000","0931 10.01 333 333099","0932 10.8 433 441099"])

    def test_volume_and_rounding(self):
        q = snap(self.record,self.day,1)
        self.assertEqual(q["turnover"],99099)
        self.assertEqual(q["volume"],9900)
        self.assertEqual(limits(q),dict(buy=Decimal("10.11"),sell=Decimal("9.91"),lots=0))
        q = snap(self.record,self.day,2)
        self.assertEqual(limits(q),dict(buy=Decimal("10.90"),sell=Decimal("10.70"),lots=1))
        self.assertEqual(limits(dict(q,close=Decimal("11")))["buy"],Decimal("10.95"))
        self.assertEqual(limits(dict(q,close=Decimal("9")))["sell"],Decimal("9.05"))

    def test_bad_rows(self):
        for row in ("0931 10.01 233 333099","0931 10.01 333 999","0931 NaN 333 333099",
                    "0931 10.01 -1 333099","0931 10 4","0932 10 333 333099",""):
            r = dict(self.record,data=[self.record["data"][0],row])
            with self.assertRaises(ValueError):
                snap(r,self.day,1)
        with self.assertRaises(ValueError):
            snap(dict(self.record,data=self.record["data"]*2),self.day,1)

    def test_dates(self):
        raw = dict(code=0,data={"sh600000":dict(data=[self.record])})
        self.assertIs(select(raw,"600000",self.day),self.record)
        raw["data"]["sh600000"]["data"].append(self.record)
        with self.assertRaises(ValueError):
            select(raw,"600000",self.day)
        for r in (dict(self.record,prec="0"),dict(self.record,prec="NaN"),dict(self.record,prec=True),
                  dict(self.record,date="20261222")):
            with self.assertRaises(ValueError):
                snap(r,self.day,1)
        for d in ("2019-01-01","2026-12-20"):
            with self.assertRaises(ValueError):
                instant(d,1)
        self.assertEqual(instant(self.day,39).isoformat(),self.day+"T10:09:00+08:00")
