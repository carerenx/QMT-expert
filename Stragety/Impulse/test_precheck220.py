"""Preselection must not consult post-cutoff data or resolve impossible shifts."""
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd
from Impulse_v220_precheck import order,validate
from Impulse_v221_lead import schedule,score,shortlist


class Precheck(unittest.TestCase):
    def test_ties(self):
        names = list("fedcba")
        f,a = order(names,{"f":1},dict.fromkeys(names,1))
        self.assertEqual(f,list("fabcd"))
        self.assertEqual(a,list("abcde"))
        ranks = dict(dip=list("abcdef"),jump=list("fedcba"))
        self.assertEqual(shortlist(ranks,names),list("afbec"))

    def test_future_price_not_visible(self):
        days = pd.bdate_range("2020-11-01",periods=80)
        matrix = np.ones((len(days),7))
        market = SimpleNamespace(codes=["510300"]+list("abcdef"),pool="fixture",days=days,
                                 close=matrix.copy(),reference=matrix.copy())
        i = days.get_loc("2020-12-31")
        a = next(schedule(market,list("abcdef")))
        market.close[i+1:,6] = 2.
        market.close[i-10,6] = 3.
        b = next(schedule(market,list("abcdef")))
        self.assertEqual(a,b)
        market.close[i,6] = 2.
        c = next(schedule(market,list("abcdef")))
        self.assertNotEqual(b["watch"],c["watch"])
        self.assertEqual(days.get_loc(c["day"])-days.get_loc(c["asof"]),11)

    def test_bad_shared_shift(self):
        keys = pd.date_range("2021-01-01",periods=44)
        a = pd.DataFrame(dict(day=keys,mode="dip",picks="a b c d e",seats=1))
        b = a.assign(picks="a b c d f")
        unique = dict(turn7={"e"},blend={"f"})
        tables = dict(turn7=a,blend=b)
        self.assertEqual(validate(tables,unique).changes.sum(),44)
        b.loc[1,"picks"] = "a b c g f"
        with self.assertRaises(AssertionError):
            validate(tables,unique)

    def test_no_backfill_and_duplicate_guard(self):
        days = ["2021-01-06","2021-03-01"]
        events = pd.DataFrame(dict(day=days,pool="blend",seats=1,unique="a"))
        plans = pd.DataFrame({"day":days[1:],"pool":"blend","asof":"2021-02-01","watch":"a b c d e"})
        rows = score(plans,events)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows.hit.tolist(),[1])
        self.assertEqual(rows.wrong.tolist(),[4])
        with self.assertRaises(AssertionError):
            score(pd.concat([plans,plans]),events)


if __name__=="__main__":
    unittest.main()
