# 离线测试 python Stragety/Impulse/test_outage123.py。见 V123.md。
import unittest
import numpy as np
from Impulse_v123_outage import build


class Outage(unittest.TestCase):
    events = {1:(12,[1,2]),2:(3,[3]),7:(12,[4]),13:(3,[5])}

    def test_skip(self):
        plan,days = build(20,self.events,1,"skip")
        self.assertEqual(days,[1,13])
        self.assertTrue((plan[:13]==-1).all())
        self.assertEqual(plan[13,0],5)

    def test_confirm_without_extension(self):
        plan,days = build(20,self.events,1,"confirm")
        self.assertEqual(days,[1,13])
        self.assertEqual(plan[1,0],-1)
        self.assertTrue((plan[2:13,0]==1).all())
        self.assertEqual(plan[13,0],5)

    def test_retry_and_clock(self):
        plan,days = build(20,self.events,1,"retry")
        self.assertEqual(days,[1,2,7])
        self.assertEqual(plan[1,0],-1)
        self.assertEqual(plan[2,0],3)
        self.assertEqual(plan[13,0],4)

    def test_late_fault(self):
        with self.assertRaises(ValueError):
            build(20,self.events,2,"retry")
        ref,days = build(20,self.events)
        for policy in ("skip","confirm","retry"):
            plan,unused = build(20,self.events,13,policy)
            np.testing.assert_array_equal(plan[:13],ref[:13])


if __name__=="__main__":
    unittest.main()
