# 离线跨日测试：python Stragety/Impulse/test_rollover97.py。只使用虚拟资金。见V97.md。
from pathlib import Path
import tempfile
import unittest
from observation_core import VERSION
from order_journal import initialize,apply

DATES = ["2026-07-31","2026-08-03","2026-08-04","2026-08-05"]
CODES = ["510300","600519","000001","600002","600003","600004"]
STOCK = CODES[1]


class Rollover(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"跨日.db"
        initialize(self.path,calendar=DATES,universe=CODES,day=DATES[0],cash=20000.,
                   positions={STOCK:100},targets=[STOCK])

    def close(self,i=0,cash=20000.,qty=100):
        positions = {STOCK:qty} if qty else {}
        return apply(self.path,DATES[i],"seal",cash=cash,positions=positions,sellable=positions,open_keys=[])

    def next(self,i=1,cash=20000.,qty=100):
        positions = {STOCK:qty} if qty else {}
        snapshot = dict(day=DATES[i],cash=cash,positions=positions,sellable=positions.copy(),open_keys=[])
        signal = dict(version=VERSION,day=DATES[i],date=DATES[i],codes=CODES,targets=[],mode="cash",remaining=0)
        return dict(signal=signal,account=snapshot,actions={})

    def roll(self,args,i=0):
        return apply(self.path,DATES[i],"roll",**args)

    def test_unsealed(self):
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.roll(self.next())
        self.assertTrue(apply(self.path,DATES[0],"inspect")["state"]["halt"])

    def test_weekend_and_odd_lot_dividend(self):
        self.assertTrue(self.close()["matched"])
        args = self.next(qty=130)
        args["actions"][STOCK] = dict(day=DATES[1],split=1.3,net=.5,pay=DATES[2])
        result = self.roll(args)
        self.assertEqual(result["state"]["claims"],{DATES[2]:50.})
        self.assertEqual(result["state"]["sellable"],{STOCK:130})
        self.assertTrue(self.close(1,qty=130)["matched"])
        paid = self.roll(self.next(2,cash=20050.,qty=130),1)
        self.assertFalse(paid["state"]["claims"])
        self.assertTrue(self.close(2,cash=20050.,qty=130)["matched"])
        self.assertEqual(self.roll(self.next(3,cash=20050.,qty=130),2)["state"]["cash"],20050.)

    def test_sellable_next_day(self):
        self.close()
        self.roll(self.next())
        order = apply(self.path,DATES[1],"intent",key="sell",code=STOCK,side=-1,qty=100,limit=50)
        self.assertTrue(order["created"])
        self.assertFalse(self.close(1)["matched"])
        with self.assertRaises(ValueError):
            self.roll(self.next(2),1)

    def test_sealed_rejects_new_intent(self):
        self.close()
        with self.assertRaisesRegex(ValueError,"session closed"):
            apply(self.path,DATES[0],"intent",key="x",code=STOCK,side=1,qty=100,limit=50.)

    def test_skip_day(self):
        self.close()
        with self.assertRaises(ValueError):
            self.roll(self.next(2))

    def test_replay_roll(self):
        self.close()
        self.roll(self.next())
        with self.assertRaises(ValueError):
            self.roll(self.next())
        self.assertIsNone(apply(self.path,DATES[1],"inspect")["state"]["halt"])

    def test_late_report(self):
        self.close()
        self.roll(self.next())
        with self.assertRaisesRegex(ValueError,"out-of-session"):
            apply(self.path,DATES[0],"report",key="old",kind="filled",qty=100)
        with self.assertRaisesRegex(ValueError,"reconciliation"):
            apply(self.path,DATES[1],"intent",key="sell",code=STOCK,side=-1,qty=100,limit=50.)

    def test_wrong_cash(self):
        self.close()
        with self.assertRaises(ValueError):
            self.roll(self.next(cash=20001.))

    def test_frozen_holding(self):
        self.close()
        args = self.next()
        args["account"]["sellable"] = {}
        with self.assertRaises(ValueError):
            self.roll(args)

    def test_foreign_order(self):
        self.close()
        args = self.next()
        args["account"]["open_keys"] = ["external"]
        with self.assertRaises(ValueError):
            self.roll(args)

    def test_bad_pay_date(self):
        self.close()
        args = self.next()
        args["actions"][STOCK] = dict(day=DATES[1],split=1.,net=2.,pay="2026-08-02")
        with self.assertRaises(ValueError):
            self.roll(args)

    def test_changed_universe(self):
        self.close()
        args = self.next()
        args["signal"]["codes"] = CODES[::-1]
        with self.assertRaises(ValueError):
            self.roll(args)


if __name__=="__main__":
    unittest.main()
