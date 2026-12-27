"""V227. Receipts known now cannot count later fills or assume sale proceeds."""
import unittest
from decimal import Decimal
from pending_receipt_core import estimate,outstanding
from order_journal import apply
from rejection_review_core import review
import test_paired177 as fixture


class Unposted(unittest.TestCase):
    def setUp(self):
        self.previous = dict(stress=True,orders={"a":dict(qty=500,code="600001",side=1,limit=10.)})
        self.result = dict(terminal={"a":None},fills={"m1":["a",100,10.,6.]},pending=["a"])

    def test_unconfirmed_and_canceled(self):
        report = outstanding(self.previous,self.result)
        item = report["receipts"][0]
        self.assertTrue(item["needs_terminal"])
        self.assertEqual((item["unposted_min"],item["unposted_max"]),(0,400))
        self.assertEqual(report["simulated_buy_ceiling"],4011.08)
        self.result["terminal"]["a"] = ["canceled",200]
        result = outstanding(self.previous,self.result)
        part = result["receipts"][0]
        self.assertFalse(part["needs_terminal"])
        self.assertEqual((part["unposted_min"],part["unposted_max"]),(100,100))
        self.assertEqual(result["simulated_buy_ceiling"],1006.52)
        self.result["fills"]["m2"] = ["a",100,9.98,1.55]
        self.result["pending"] = []
        self.assertFalse(outstanding(self.previous,self.result)["receipts"])

    def test_filled_without_terminal_stays_pending(self):
        self.result["fills"]["m2"] = ["a",400,10.,6.08]
        report = outstanding(self.previous,self.result)
        self.assertEqual(report["simulated_buy_ceiling"],0.)
        self.assertEqual(len(report["receipts"]),1)
        self.assertTrue(report["receipts"][0]["needs_terminal"])
        self.assertFalse(report["cash_is_available_balance"])
        with self.assertRaisesRegex(ValueError,"unresolved list"):
            outstanding(self.previous,dict(self.result,pending=[]))

    def test_no_sale_credit_or_wrong_quantity(self):
        self.previous["orders"]["a"]["side"] = -1
        result = outstanding(self.previous,self.result)
        self.assertEqual(result["simulated_buy_ceiling"],0.)
        self.assertIsNone(result["receipts"][0]["simulated_buy_ceiling"])
        self.result["terminal"]["a"] = ["canceled",50]
        with self.assertRaisesRegex(ValueError,"terminal quantity"):
            outstanding(self.previous,self.result)

    def test_rounding_and_commission(self):
        self.assertEqual(estimate(0,90.,True),Decimal(0))
        self.assertEqual(estimate(100,10.01,True),Decimal("1007.53"))
        self.assertEqual(estimate(2000,10.,True),Decimal("20036.40"))

    def test_full_receipt_chain(self):
        case = fixture.PairedJournal()
        case.setUp()
        self.addCleanup(case.doCleanups)
        day = fixture.DAYS[1]
        case.roll(1)
        apply(case.db,day,"minute",**fixture.tick(1,40))
        sent = apply(case.db,day,"minute",**fixture.tick(1,41))["requests"]
        key = sent[0][0]
        messages = [(key,"canceled",100)]+[(r[0],"rejected",0) for r in sent[1:]]
        with self.assertRaisesRegex(ValueError,"paired order rejected"):
            apply(case.db,day,"minute",**fixture.tick(1,42,messages))
        start = review(case.db,day)
        self.assertEqual(start["simulated_buy_ceiling"],1016.54)
        snapshot = dict(cash=48994.,positions={sent[0][1]:100},sellable={},open_keys=[])
        detail = dict(day=day,args=[key,"trade",100,"post",10.,6.])
        extra = dict(day=day,incident=start["incident"],reports=[detail,detail],snapshot=snapshot)
        end = review(case.db,day,extra)
        self.assertEqual(end["status"],"matched")
        self.assertEqual(end["simulated_buy_ceiling"],0.)
        self.assertTrue(end["locked"])
        self.assertFalse(end["receipts"])
        self.assertFalse(end["cash_is_available_balance"])
        self.assertEqual(start,review(case.db,day))


if __name__=="__main__":
    unittest.main()
