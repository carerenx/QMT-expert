"""Independent first-entry allocation checks for upper funding estimates."""
from decimal import Decimal
from random import Random
import unittest
from buffered_core import allocate_budget
from lot_affordability_core import evaluate,lot,prior_cases
from order_guard import start

CODES = ["600001","600002","600003","600004","600005"]
DAY = "2026-07-01"


def actual(mode,capital,prices,refs,zero=False):
    book = start(DAY,capital,{},CODES,True)
    quotes = {c:dict(code=c,minute=39,day=DAY,close=prices[c],reference=refs[c],volume=20000) for c in CODES}
    if zero:
        quotes[CODES[-1]]["volume"] = 0
    return allocate_budget(book,41,CODES,quotes,exposure=.5 if mode=="dip" else 1.,entry_cap=.25)["budget"]


class Funds(unittest.TestCase):
    def test_invalid_or_edge(self):
        self.assertEqual(lot(10.)["limit"],Decimal("10.95"))
        self.assertEqual(lot(10.,10.)["cost"],Decimal("1016.5352"))
        for bad in (0,-1,True,float("inf"),float("nan"),"1"):
            with self.assertRaises(ValueError):
                lot(bad)
        refs = dict.fromkeys(CODES,40.)
        limit = evaluate("dip",50000,CODES,refs)["threshold"]
        self.assertTrue(evaluate("dip",limit,CODES,refs)["check"])
        self.assertFalse(evaluate("dip",limit+.01,CODES,refs)["check"])
        with self.assertRaises(ValueError):
            evaluate("jump",30000,CODES[:4],refs)
        with self.assertRaises(ValueError):
            evaluate("jump",30000,CODES[:-1]+CODES[:1],refs)

    def test_prior(self):
        names = CODES+["600006","600007"]
        refs = dict(zip(names,[5.,15.,30.,40.,20.,70.,100.],strict=True))
        cases = prior_cases("dip",30000,names,refs)
        self.assertEqual(cases["estimate"]["codes"],CODES)
        self.assertEqual(cases["ceiling"]["codes"][0],"600006")
        self.assertNotIn("600007",cases["ceiling"]["codes"])
        self.assertIsNone(prior_cases("jump",50000,names[:3],refs)["estimate"])

    def test_volume_counterexample(self):
        refs = dict.fromkeys(CODES,10.)
        refs[CODES[0]] = 70.
        self.assertFalse(evaluate("dip",40000,CODES,refs)["check"])
        need = float(lot(70.,70.)["cost"])
        self.assertGreater(actual("dip",40000,refs,refs)[CODES[0]],need)
        self.assertLess(actual("dip",40000,refs,refs,True)[CODES[0]],need)

    def test_bound_in_randomized_allocations(self):
        rng = Random(214)
        count = 0
        for i in range(600):
            mode = "dip" if i%2 else "jump"
            ref = {c:rng.randint(300,9750)/100 for c in CODES}
            px = {c:round(ref[c]*rng.uniform(.90,1.10),2) for c in CODES}
            money = rng.randint(15000,100000)
            ceiling = evaluate(mode,money,CODES,ref)
            if ceiling["check"]:
                continue
            count += 1
            slots = actual(mode,money,px,ref)
            for c in CODES:
                self.assertGreaterEqual(slots[c],float(lot(ref[c],px[c])["cost"]))
        self.assertGreater(count,200)
