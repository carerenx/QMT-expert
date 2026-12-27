# 离线合成测试 python Stragety/Impulse/test_listing193.py。见V193.md，无交易入口。
from copy import deepcopy
import unittest
from listing_core import release
from observation_core import VERSION
from order_guard import prepare,report,start
from paper_core import propose
from session_guard import open_next,schedule

CODE = "600570"
DATES = ["2022-08-17","2022-08-18","2022-08-19"]
CODES = ["510300",CODE,"000001","000002","600001","600002"]
CONFIG = schedule(DATES,CODES)


def snapshot(day,qty,available,cash=10000.):
    return dict(day=day,positions={CODE:qty},sellable={CODE:available},cash=cash,open_keys=[])


def signal(day):
    return dict(date=day,codes=CODES,version=VERSION,targets=[],mode="cash",remaining=0)


def quote(day,t):
    return {CODE:dict(day=day,minute=t-2,code=CODE,reference=31.81,close=31.98,volume=50000)}


class Listing(unittest.TestCase):
    def setUp(self):
        self.last = start(DATES[0],10000.,{CODE:300},[CODE],True)
        self.last.update(sealed=True,paired=[],listing_policy="verified",locks={})
        self.action = {CODE:dict(day=DATES[1],split=1.3,net=.08,pay=DATES[2])}
        self.account = snapshot(DATES[1],390,300)

    def roll(self):
        return open_next(self.last,CONFIG,signal(DATES[1]),self.account,self.action)

    def test_sale_release_and_claim(self):
        state = self.roll()
        self.assertEqual(state["claims"],{DATES[2]:24.})
        with self.assertRaisesRegex(ValueError,"not sellable"):
            prepare(state,"early",CODE,-1,390,31.57)
        active,requests = propose(state,40,CODES,quote(DATES[1],40),age=2)
        self.assertEqual(requests,[("40/"+CODE,CODE,-1,300,31.67)])
        key = requests[0][0]
        report(active,key,"filled",300)
        report(active,key,"trade",300,"fill",31.98,29.)
        self.assertEqual(active["positions"],{CODE:90})
        self.assertFalse(active["sellable"])
        self.assertFalse(propose(active,43,CODES,quote(DATES[1],43),age=2)[1])
        active["targets"] = ["000001"]
        with self.assertRaisesRegex(ValueError,"sale incomplete"):
            prepare(active,"buy","000001",1,100,10.)
        active.update(sealed=True,paired=[])
        account = snapshot(DATES[2],90,90,10000.+300*31.98-29.+24.)
        again = open_next(active,CONFIG,signal(DATES[2]),account,{})
        self.assertEqual(again["sellable"],{CODE:90})
        self.assertFalse(again["claims"] or again["locks"])
        self.assertTrue(prepare(again,"released",CODE,-1,90,31.15))

    def test_conflicting_snapshot(self):
        self.account["sellable"][CODE] = 390
        with self.assertRaisesRegex(ValueError,"opening snapshot mismatch"):
            self.roll()

    def test_omitted_or_wrong_action(self):
        self.action[CODE]["split"] = 1.2
        with self.assertRaisesRegex(ValueError,"split ratio"):
            self.roll()
        self.action = {}
        self.account = snapshot(DATES[1],300,300)
        with self.assertRaisesRegex(ValueError,"split ratio"):
            self.roll()

    def test_unknown_or_partial_event(self):
        for code,day,qty,calendar,reason in [
                ("600001",DATES[1],300,DATES,"unverified listing"),
                (CODE,DATES[1],301,DATES,"fractional"),
                (CODE,DATES[1],300,DATES[:2],"outside calendar")]:
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                release(code,day,1.3,qty,calendar)

    def test_damaged_locks(self):
        state = deepcopy(self.roll())
        state.update(sealed=True,paired=[])
        state["locks"][CODE]["qty"] = 89
        with self.assertRaisesRegex(ValueError,"invalid locked inventory"):
            open_next(state,CONFIG,signal(DATES[2]),snapshot(DATES[2],390,390,10024.),{})

    def test_explicit_reproduction_only(self):
        self.account["sellable"][CODE] = 390
        self.last.pop("listing_policy")
        with self.assertRaisesRegex(ValueError,"unverified listing policy"):
            self.roll()
        self.last["listing_policy"] = "legacy"
        self.assertEqual(self.roll()["sellable"],{CODE:390})

    def test_same_day_release(self):
        for code,day,split,qty in [("002881","2022-06-10",1.3,30),("002030","2021-05-19",1.6,60)]:
            self.assertEqual(release(code,day,split,100,[day]),(day,qty))


if __name__=="__main__":
    unittest.main()
