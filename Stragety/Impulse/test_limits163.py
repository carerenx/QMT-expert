# 离线合成测试 python Stragety/Impulse/test_limits163.py。见 V163.md。
import unittest
from buffered_core import allocate_budget,batch
from order_guard import start,report

DAY = "2025-06-30"
CODES = ["600000","600001","600002","600003","600004"]


def quotes(minute=41):
    return {c:dict(code=c,day=DAY,minute=minute-2,close=p,reference=p,volume=100000)
            for c,p in zip(CODES,[60.,5.,5.,5.,5.])}


class LimitsTest(unittest.TestCase):
    def test_one_lot_after_fresh_start(self):
        initial = start(DAY,10000.,{},CODES,True)
        regular = allocate_budget(initial,41,CODES,quotes())
        carry = allocate_budget(initial,41,CODES,quotes(),carry_cap=.25)
        self.assertEqual(regular,carry)
        self.assertGreater(regular["budget"][CODES[0]],6000.)
        capped,orders = batch(initial,41,CODES,quotes(),entry_cap=.25)
        self.assertEqual(capped["budget"][CODES[0]],2500.)
        self.assertNotIn(CODES[0],[r[1] for r in orders])
        for c in CODES[1:]:
            self.assertEqual(capped["budget"][c],regular["budget"][c])
        self.assertIsNone(initial["budget"])

    def test_last_slot_with_retries(self):
        held = dict.fromkeys(CODES[:4],100)
        initial = start(DAY,12500.,held,CODES,True)
        capped,orders = batch(initial,41,CODES,quotes(),entry_cap=.25)
        carry = allocate_budget(initial,41,CODES,quotes(),carry_cap=.25)
        self.assertEqual(carry["budget"],capped["budget"])
        self.assertEqual(capped["budget"],{CODES[4]:5000.})
        self.assertEqual(len(orders),1)
        self.assertEqual(orders[0][3],900)
        key = orders[0][0]
        report(capped,key,"trade",400,"part",5.,9.)
        report(capped,key,"canceled",400)
        retry,more = batch(capped,52,CODES,quotes(52),entry_cap=.25)
        self.assertEqual(retry["budget"][CODES[4]],2991.)
        self.assertEqual(more[0][3],500)
        self.assertLess(more[0][3]*more[0][4]+2009.,5000.)

    def test_lower_exposure_and_reject_conflicts(self):
        initial = start(DAY,10000.,{},CODES,True)
        half = allocate_budget(initial,41,CODES,quotes(),exposure=.5,entry_cap=.25)
        self.assertLessEqual(sum(half["budget"].values()),5000.00001)
        for bad in [True,.0,-.5,2.,float("nan")]:
            with self.assertRaises(ValueError):
                allocate_budget(initial,41,CODES,quotes(),entry_cap=bad)
        with self.assertRaises(ValueError):
            allocate_budget(initial,41,CODES,quotes(),carry_cap=.25,entry_cap=.25)


if __name__=="__main__":
    unittest.main()
