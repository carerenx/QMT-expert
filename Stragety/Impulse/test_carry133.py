# 离线合成检查 python Stragety/Impulse/test_carry133.py。见 V133.md。
import unittest
from order_guard import start,report
from buffered_core import batch


class Carry(unittest.TestCase):
    def setUp(self):
        self.codes = ["600001","600002","600003","600004","600005"]
        self.day = "2024-06-06"
        self.quotes = {c:dict(code=c,day=self.day,minute=36,close=10.,volume=1000000,reference=10.)
                       for c in self.codes}
        self.hold = dict.fromkeys(self.codes[:4],100)

    def test_last_slot(self):
        state = start(self.day,16000.,self.hold,self.codes)
        changed,requests = batch(state,38,self.codes,self.quotes,.25)
        self.assertEqual(changed["budget"],{"600005":5000.})
        self.assertEqual(requests[0][3],400)
        self.assertIsNone(state["budget"])
        self.assertEqual(batch(state,38,self.codes,self.quotes)[1][0][3],1500)

    def test_no_change_when_empty(self):
        state = start(self.day,30000.,{},self.codes)
        self.quotes["600005"].update(close=85.,reference=85.)
        self.assertEqual(batch(state,38,self.codes,self.quotes,.25),batch(state,38,self.codes,self.quotes))

    def test_no_redistribution_or_repricing(self):
        state = start(self.day,16000.,self.hold,self.codes)
        changed,requests = batch(state,38,self.codes,self.quotes,.25)
        report(changed,requests[0][0],"canceled",0)
        for q in self.quotes.values():
            q["minute"] = 42
        self.quotes["600001"]["close"] = 11.
        updated,retry = batch(changed,44,self.codes,self.quotes,.25)
        self.assertEqual(updated["budget"],{"600005":5000.})
        self.assertEqual(retry[0][3],400)

    def test_stale_holding(self):
        state = start(self.day,16000.,self.hold,self.codes)
        self.quotes["600001"]["minute"] = 35
        with self.assertRaisesRegex(ValueError,"stale holding"):
            batch(state,38,self.codes,self.quotes,.25)

    def test_cannot_fund_lot(self):
        state = start(self.day,16000.,self.hold,self.codes)
        self.quotes["600005"].update(close=60.,reference=60.)
        updated,requests = batch(state,38,self.codes,self.quotes,.25)
        self.assertEqual(requests,[])
        self.assertEqual(updated["exhausted"],["600005"])


if __name__=="__main__":
    unittest.main()
