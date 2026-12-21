# 离线测试 python Stragety/Impulse/test_batch108.py。合成账户，无外部接入，见 V108.md。
import unittest
from paper_core import propose
from order_guard import start,report,free_cash


class Batch(unittest.TestCase):
    def setUp(self):
        self.codes = [f"60000{i}" for i in range(5)]
        self.day = "2026-12-21"
        self.state = start(self.day,100000,{},self.codes)
        self.quotes = {c:dict(code=c,day=self.day,minute=37,reference=10.,close=10.,volume=200000) for c in self.codes}

    def test_hold(self):
        state,orders = propose(self.state,38,self.codes,self.quotes)
        self.assertEqual(len(orders),5)
        self.assertFalse(self.state["orders"])
        self.assertTrue(0<=free_cash(state)<5000)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            propose(state,39,self.codes,self.quotes)

    def test_age(self):
        for offset in (0,1,2):
            with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
                propose(self.state,39+offset,self.codes,self.quotes)
        for age in (1,2,3):
            self.assertEqual(len(propose(self.state,37+age,self.codes,self.quotes,age)[1]),5)

    def test_last_bad(self):
        self.quotes[self.codes[-1]]["day"] = "2026-12-18"
        with self.assertRaisesRegex(ValueError,"snapshot mismatch"):
            propose(self.state,38,self.codes,self.quotes)
        self.assertFalse(self.state["orders"])
        self.assertIsNone(self.state["budget"])

    def test_expiry(self):
        state,orders = propose(self.state,38,self.codes,self.quotes)
        for key,*rest in orders:
            report(state,key,"canceled",0)
        self.assertEqual(propose(state,43,self.codes,self.quotes)[1],[])
        for q in self.quotes.values():
            q["minute"] = 43
        self.assertEqual(len(propose(state,44,self.codes,self.quotes)[1]),5)

    def test_unsold(self):
        state = start(self.day,50000,{self.codes[0]:100},self.codes[1:])
        self.assertEqual(propose(state,57,self.codes,self.quotes)[1],[])


if __name__=="__main__":
    unittest.main()
