# 离线测试 python Stragety/Impulse/test_callbacks129.py。无外部连接，见 V129.md。
import json
import unittest
from types import SimpleNamespace
from Impulse_v129_callbacks import batch,fee_stress,split_extra
from order_guard import start,report,free_cash,active


class Callbacks(unittest.TestCase):
    def setUp(self):
        self.code = "600001"
        self.day = "2026-04-15"
        self.state = start(self.day,30000.,{},[self.code],True)
        self.state,orders = self.send(41)
        self.key = orders[0][0]
        self.assertEqual(orders[0][3],500)

    def send(self,minute):
        q = dict(code=self.code,day=self.day,minute=minute-2,close=10.,reference=10.,volume=100000)
        return batch(self.state,minute,["510300",self.code],{self.code:q})

    def test_late_fill_and_restart(self):
        before = free_cash(self.state)
        report(self.state,self.key,"cancel_requested")
        report(self.state,self.key,"cancel_failed")
        self.assertEqual(before,free_cash(self.state))
        report(self.state,self.key,"canceled",200)
        self.state = json.loads(json.dumps(self.state))
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.send(47)
        report(self.state,self.key,"trade",100,"a",10.,0.)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.send(48)
        report(self.state,self.key,"trade",100,"b",10.,8.)
        self.state = json.loads(json.dumps(self.state))
        report(self.state,self.key,"trade",100,"b",10.,8.)
        self.assertEqual(self.state["cash"],27992.)
        self.assertEqual(self.state["budget"][self.code],3992.)
        self.assertEqual(self.send(49)[1][0][3],300)

    def test_missing_terminal(self):
        report(self.state,self.key,"trade",500,"a",10.,12.)
        self.assertIn(self.key,active(self.state))
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.send(50)
        report(self.state,self.key,"filled",500)
        self.assertFalse(self.send(50)[1])

    def test_late_conflict(self):
        report(self.state,self.key,"canceled",0)
        with self.assertRaisesRegex(ValueError,"late conflict"):
            report(self.state,self.key,"trade",100,"z",10.,6.)
        with self.assertRaisesRegex(ValueError,"unresolved"):
            self.send(50)

    def test_wait(self):
        report(self.state,self.key,"canceled",0)
        self.assertFalse(self.send(46)[1])
        self.assertEqual(len(self.send(47)[1]),1)

    def test_minimum_commission(self):
        self.assertEqual(split_extra(100,10.),0.)
        self.assertEqual(split_extra(200,10.),5.)
        x = SimpleNamespace(side=1,code=self.code,submit=200,limit=10.,qty=100,price=10.,fee=6.52)
        self.state["budget"][self.code] = 2010.
        self.assertEqual(fee_stress(self.state,[x]),(1,1,0,5.))

    def test_missed_snapshot(self):
        self.state = start(self.day,30000.,{},[self.code],True)
        with self.assertRaisesRegex(ValueError,"missed budget"):
            self.send(42)


if __name__=="__main__":
    unittest.main()
