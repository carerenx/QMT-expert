"""Offline boundaries and slot changes. See V217.md and V218.md."""
from decimal import Decimal
import unittest
from Impulse_v217_boundary import sides,remove_lot,EXTRA,MISSING
from lot_affordability_core import lot
from lot_sensitivity_core import adjacent,change,limits
from order_guard import start


class Boundaries(unittest.TestCase):
    def test_nearest_strict_cents(self):
        self.assertEqual(sides(38199.84),[38199.83,38199.85])
        self.assertEqual(adjacent(Decimal("38199.840")),(38199.83,38199.85))
        self.assertEqual(adjacent(Decimal("30005.5088")),(30005.50,30005.51))
        with self.assertRaises(AssertionError):
            sides(30005.5088)

    def test_component(self):
        amounts = {i:lot(10.) for i in range(5)}
        self.assertEqual(limits("jump",amounts)[1],"total")
        amounts[2] = lot(40.)
        self.assertEqual(limits("jump",amounts)[1],"single")
        self.assertEqual(limits("dip",amounts)[1],"total")

    def test_quantity_switch(self):
        a = dict(cash=101,quantities=[200,0,0,100,100],ready=3,affordable=3)
        b = dict(cash=103,quantities=[100]*5,ready=5,affordable=5)
        result = change({},a,b,102,"edge")
        self.assertTrue(result["reduced"] and result["expanded"] and result["cross"])
        self.assertEqual(result["gain"],2)
        self.assertEqual(result["changes"],3)

    def test_remove_does_not_change_original(self):
        day = "2026-06-11"
        codes = [EXTRA,MISSING,"000725","600522","600584"]
        state = start(day,29000.,{EXTRA:200,"000725":500},codes,True)
        quotes = {c:dict(code=c,day=day,minute=39,volume=100000,close=40.,reference=40.) for c in codes}
        quotes[EXTRA]["close"] = 17.
        quotes["000725"]["close"] = 6.
        slot = remove_lot(state,quotes,codes,1700.)
        self.assertGreater(slot,4000)
        self.assertEqual(state["positions"][EXTRA],200)
        self.assertEqual(state["cash"],29000.)


if __name__=="__main__":
    unittest.main()
