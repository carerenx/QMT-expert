"""Synthetic transactional account checks. No market or broker transport."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from observation_core import VERSION
from order_guard import quote_age
from order_journal import apply,initialize

DAYS = ["2026-07-31","2026-08-03","2026-08-04"]
DAY = DAYS[1]
CODES = ["510300","600001","600002","600003","600004","600005","600006"]


class Age(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"account.db"
        self.config = dict(day=DAYS[0],cash=50000.,positions={},targets=[],stress=True)
        self.names = CODES[1:6]

    def open_day(self):
        initialize(self.path,calendar=DAYS,universe=CODES,budget_policy="lots",stepped=True,
                   quote_age=3,**self.config)
        empty = dict(cash=50000.,positions={},sellable={},open_keys=[])
        signal = dict(version=VERSION,date=DAY,codes=CODES,mode="dip",remaining=11,targets=self.names)
        apply(self.path,DAYS[0],"seal",**empty)
        current = apply(self.path,DAYS[0],"roll",signal=signal,account=dict(day=DAY,**empty),actions={})
        self.assertEqual(current["state"]["quote_age"],3)

    def step(self,t,age):
        quotes = {c:dict(day=DAY,code=c,reference=10.,close=10.,volume=20000,minute=t-age) for c in self.names}
        return apply(self.path,DAY,"minute",minute=t,reports=[],quotes=quotes)

    def test_input(self):
        self.assertEqual(quote_age({}),2)
        for value in (True,3.,1,4,None):
            with self.assertRaises(ValueError):
                quote_age(dict(quote_age=value))
            with self.assertRaises(ValueError):
                initialize(self.path,quote_age=value,**self.config)
        with self.assertRaises(ValueError):
            initialize(self.path,quote_age=3,**self.config)
        self.assertFalse(self.path.exists())

    def test_persist_and_retry(self):
        self.open_day()
        self.assertFalse(self.step(40,3)["created"])
        first = self.step(41,3)
        self.assertEqual(len(first["requests"]),5)
        self.assertEqual(self.step(41,3)["requests"],[])
        self.assertEqual(first["state"]["quote_age"],3)

    def test_conflict(self):
        self.open_day()
        self.step(40,3)
        with self.assertRaises(ValueError):
            self.step(41,2)
        state = apply(self.path,DAY,"inspect")["state"]
        self.assertTrue(state["halt"])
        self.assertFalse(state["orders"])
