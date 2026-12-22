# 离线测试 python Stragety/Impulse/test_exit114.py。只检查清仓窗口，见 V114.md。
import unittest
from order_guard import start
from paper_core import propose


class Exit(unittest.TestCase):
    def batch(self,minute,stress=False,targets=None,minutes=60):
        codes = ["600000","600001"]
        state = start("2026-12-22",0,{codes[0]:137},targets or [],stress)
        quote = dict(day=state["day"],code=codes[0],minute=minute-2,close=10.,reference=10.,volume=50000)
        return propose(state,minute,codes,{codes[0]:quote},2,minutes)[1]

    def test_only_cash(self):
        self.assertFalse(self.batch(57,minutes=20))
        self.assertFalse(self.batch(57,targets=["600001"]))
        self.assertEqual(self.batch(57)[0][2:4],(-1,137))

    def test_boundary(self):
        self.assertTrue(self.batch(96))
        self.assertFalse(self.batch(97))
        self.assertFalse(self.batch(39,True))
        self.assertTrue(self.batch(99,True))
        self.assertFalse(self.batch(60,True,["600001"]))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            self.batch(100,True)
        with self.assertRaises(ValueError):
            self.batch(60,minutes=61)


if __name__=="__main__":
    unittest.main()
