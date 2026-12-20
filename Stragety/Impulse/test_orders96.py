# 离线测试：python Stragety/Impulse/test_orders96.py。标准库，不连接交易账户。见V96.md。
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from order_journal import apply,initialize
from order_guard import free_cash

DAY = "2026-08-06"
A = "600519"
B = "000001"
C = "000002"


class Orders(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"orders.db"
        initialize(self.path,day=DAY,cash=100000,positions={},targets=[A,B,C])

    def call(self,command,**args):
        return apply(self.path,DAY,command,**args)

    def buy(self,key="one",code=A,qty=1000):
        return self.call("intent",key=key,code=code,side=1,qty=qty,limit=15)

    def event(self,kind,qty=0,key="one",**kwargs):
        return self.call("report",key=key,kind=kind,qty=qty,**kwargs)

    def fill(self,qty,trade_id="T1",key="one"):
        return self.event("trade",qty,key,trade_id=trade_id,price=14.,fee=5.)

    def sell_fixture(self):
        self.path = self.path.with_name("sale.db")
        initialize(self.path,day=DAY,cash=500,positions={C:140},targets=[A])
        self.call("intent",key="one",code=C,side=-1,qty=140,limit=13.)

    def test_crash_after_intent(self):
        script = """import os,sys
from order_journal import apply
a=apply(sys.argv[1],"2026-08-06","intent",key="one",code="600519",side=1,qty=1000,limit=15)
os._exit(23 if a["created"] else 24)"""
        child = subprocess.run([sys.executable,"-c",script,self.path],cwd=Path(__file__).parent)
        self.assertEqual(child.returncode,23)
        self.assertFalse(self.buy()["created"])
        with self.assertRaisesRegex(ValueError,"unsettled"):
            self.buy(key="other")
        self.assertEqual(self.call("inspect")["unsettled"],["one"])

    def test_parallel_same_key(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _:self.buy()["created"],range(2)))
        self.assertEqual(sorted(results),[False,True])

    def test_cancel_failure_and_late_trade(self):
        self.buy()
        self.fill(300)
        self.event("cancel_requested")
        failed = self.event("cancel_failed")
        self.assertLess(free_cash(failed["state"]),86000)
        with self.assertRaisesRegex(ValueError,"unsettled"):
            self.buy("another")
        self.fill(400,"T2")
        self.event("canceled",700)
        self.assertTrue(self.buy("remainder",qty=300)["created"])

    def test_cancel_before_fills(self):
        self.buy()
        self.event("canceled",600)
        self.fill(100)
        with self.assertRaises(ValueError):
            self.buy("new")
        self.fill(500,"T2")
        duplicate = self.fill(500,"T2")
        self.assertEqual(duplicate["state"]["positions"],{A:600})
        self.assertEqual(duplicate["state"]["cash"],91590)
        self.assertFalse(duplicate["unsettled"])
        self.assertFalse(self.buy()["created"])

    def test_trade_before_complete(self):
        self.buy()
        self.fill(1000)
        with self.assertRaises(ValueError):
            self.buy("new",qty=100)
        self.event("filled",1000)
        self.assertTrue(self.call("snapshot",cash=85995,positions={A:1000},sellable={},open_keys=[])["matched"])

    def test_terminal_conflict_persists(self):
        self.buy()
        self.event("rejected")
        with self.assertRaises(ValueError):
            self.fill(100)
        self.assertTrue(self.call("inspect")["state"]["halt"])
        with self.assertRaisesRegex(ValueError,"reconciliation"):
            self.buy("new",B)

    def test_execution_conflict(self):
        self.buy()
        self.fill(100)
        with self.assertRaisesRegex(ValueError,"execution conflict"):
            self.fill(200)
        self.assertEqual(self.call("inspect")["state"]["positions"],{A:100})

    def test_unknown_event_locks(self):
        with self.assertRaises(ValueError):
            self.event("rejected")
        with self.assertRaises(ValueError):
            self.buy()

    def test_reject_allows_new_id(self):
        self.buy()
        self.event("rejected")
        self.assertFalse(self.buy()["created"])
        self.assertTrue(self.buy("retry")["created"])

    def test_T1_and_slot(self):
        self.buy()
        self.fill(1000)
        self.event("filled",1000)
        with self.assertRaises(ValueError):
            self.call("intent",key="sell",side=-1,code=A,qty=1000,limit=10.)
        with self.assertRaises(ValueError):
            self.buy("new",qty=500)

    def test_unconfirmed_sale(self):
        self.sell_fixture()
        self.fill(140)
        with self.assertRaisesRegex(ValueError,"sale incomplete"):
            self.buy("retry",qty=100)
        self.event("filled",140)
        self.assertTrue(self.call("snapshot",cash=2455,positions={},sellable={},open_keys=[])["matched"])

    def test_partial_sale(self):
        self.sell_fixture()
        self.fill(100)
        self.event("canceled",100)
        with self.assertRaisesRegex(ValueError,"sale incomplete"):
            self.buy("new",qty=100)
        with self.assertRaisesRegex(ValueError,"not sellable"):
            self.call("intent",key="oversell",code=C,side=-1,qty=100,limit=14.)
        self.assertTrue(self.call("intent",key="rest",code=C,side=-1,qty=40,limit=14.)["created"])

    def test_foreign_order(self):
        self.assertFalse(self.call("snapshot",cash=100000,positions={},sellable={},open_keys=["foreign"])["matched"])
        with self.assertRaises(ValueError):
            self.buy()

    def test_wrong_position(self):
        self.assertFalse(self.call("snapshot",cash=100000,positions={C:100},sellable={},open_keys=[])["matched"])
        self.assertFalse(self.call("snapshot",cash=100000,positions={},sellable={},open_keys=[])["matched"])

    def test_wrong_cash(self):
        self.assertFalse(self.call("snapshot",cash=99990,positions={},sellable={},open_keys=[])["matched"])

    def test_wrong_sellable(self):
        self.assertFalse(self.call("snapshot",cash=100000,positions={},sellable={A:100},open_keys=[])["matched"])

    def test_missing_open_list(self):
        self.assertFalse(self.call("snapshot",cash=100000,positions={},sellable={},open_keys=None)["matched"])

    def test_missing_terminal_quantity(self):
        self.buy()
        with self.assertRaises(ValueError):
            self.call("report",key="one",kind="canceled")
        self.assertTrue(self.call("inspect")["state"]["halt"])
        self.assertEqual(self.call("inspect")["unsettled"],["one"])

    def test_nan_trade_blocks_after_reopening(self):
        self.buy()
        with self.assertRaises(ValueError):
            self.event("trade",100,trade_id="err",price=float("nan"),fee=5)
        with self.assertRaisesRegex(ValueError,"reconciliation"):
            self.buy("new",B)

    def test_prior_day_and_missing_file(self):
        with self.assertRaisesRegex(ValueError,"wrong session"):
            apply(self.path,"2026-08-07","inspect")
        with self.assertRaises(sqlite3.OperationalError):
            apply(self.path.with_name("absent.db"),DAY,"inspect")


if __name__=="__main__":
    unittest.main()
