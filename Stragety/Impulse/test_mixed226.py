"""No market source, only synthetic paired states and receipt timing."""
from types import SimpleNamespace
import unittest
from order_journal import apply
from order_guard import active
from single_rejection_core import inventory,experiment
import test_paired177 as fixture


class Mixed(unittest.TestCase):
    def setUp(self):
        case = fixture.PairedJournal()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.roll(1)
        day = fixture.DAYS[1]
        apply(case.db,day,"minute",**fixture.tick(1,40))
        self.initial = apply(case.db,day,"minute",**fixture.tick(1,41))["state"]
        self.m = SimpleNamespace(codes=fixture.CODES,pool="paired")
        self.ticks = {day:{t:fixture.tick(1,t) for t in range(42,45)}}
        self.trades = {}
        self.key = next(iter(active(self.initial)))
        for key,item in active(self.initial).items():
            self.ticks[day][42]["reports"].append(dict(day=day,args=[key,"canceled",100]))
            self.ticks[day][43]["reports"].append(dict(day=day,args=[key,"trade",100,key+"/41",10.,6.]))
            self.trades[day,key] = [SimpleNamespace(code=item["code"],qty=100,price=10.,fee=6.,minute=41,detail=43)]
        self.evidence = (self.ticks,{},self.trades)

    def test_one_rejected_rest_settle(self):
        for lag in (1,2):
            result = experiment(self.m,"strict",self.initial,self.evidence,self.key,lag)
            self.assertEqual(result["details"],4)
            self.assertEqual(result["change"],-4024. if lag==1 else 0.)
            self.assertEqual(result["pending"],4 if lag==1 else 0)
            self.assertEqual(result["filled_before"],4 if lag==1 else 0)
            self.assertFalse(result["unlocked"])
            self.assertFalse(self.initial["fills"])

    def test_fee_disagreement(self):
        for group in self.trades.values():
            group[0].fee += .01
        with self.assertRaises(AssertionError):
            experiment(self.m,"strict",self.initial,self.evidence,self.key,1)

    def test_sell_changes_available_inventory(self):
        pos = {"600001":200}
        opening = dict(cash=2000.,positions=pos,sellable=pos.copy())
        leg = SimpleNamespace(code="600001",qty=-100,price=10.,fee=6.)
        partial = inventory(opening,[leg])
        self.assertEqual(partial["cash"],2994.)
        self.assertEqual(partial["positions"],{"600001":100})
        self.assertEqual(partial["sellable"],partial["positions"])
        self.assertEqual(inventory(opening,[leg,leg])["positions"],{})
        self.assertEqual(pos["600001"],200)


if __name__=="__main__":
    unittest.main()
