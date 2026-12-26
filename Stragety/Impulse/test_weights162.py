# 离线检查 python Stragety/Impulse/test_weights162.py。仅合成账户，见V162.md。
import unittest
from types import SimpleNamespace
import numpy as np
from weight_core import crossing,purchase_info


class AttributionTest(unittest.TestCase):
    def test_first_crossing(self):
        self.assertTrue(crossing(310,10,1.,1000.,10.))
        self.assertFalse(crossing(300,10,1.,1000.,10.))
        self.assertFalse(crossing(310,1,1.,1000.,1.))
        self.assertFalse(crossing(310,0,1.,1000.,0.))
        self.assertFalse(crossing(310,-100,1.,1000.,-100.))
        self.assertTrue(crossing(310,9,1.,1000.,14.))

    def test_residual_vs_top_up(self):
        bars = np.ones((1,241,6))
        bars[:,:,3] = 10.
        codes = set("abcde")
        cache = {c:dict(bars=bars,reference=[10.]) for c in codes}
        orders = [SimpleNamespace(code="e",minute=41,qty=500,price=10.,fee=13.)]
        held = dict.fromkeys("abcd",400)
        args = (held,codes,14000.,orders,"2025-06-30",cache,0,True,{})
        unfilled = purchase_info(*args,set())["e"]
        self.assertEqual(unfilled["allowed"],14000.)
        self.assertEqual(unfilled["source"],"remaining")
        add = purchase_info(*args,{"2025-06-30"})["e"]
        self.assertEqual(add["allowed"],6000.)
        self.assertEqual(add["source"],"refill")
        capped = purchase_info(*args,set(),("carry",.25))["e"]
        self.assertEqual(capped["allowed"],7500.)
        orders[0].qty = 600
        with self.assertRaises(AssertionError):
            purchase_info(*args,{"2025-06-30"})


if __name__=="__main__":
    unittest.main()
