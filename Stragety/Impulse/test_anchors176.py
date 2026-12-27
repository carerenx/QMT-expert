# 离线合成检查 python Stragety/Impulse/test_anchors176.py。无实盘入口，见V176.md。
from copy import deepcopy
import unittest
import pandas as pd
from dual_anchor_core import check_pair,SOURCES
from observation_core import VERSION


def sample(last):
    days = pd.bdate_range("2025-03-03",periods=23).strftime("%Y-%m-%d").tolist()
    codes = ["510300","600001","600002","600003","600004","600005","600006"]
    turnover = [[2e8]*7 for i in range(20)]
    daily = [[4.]+[10.]*6 for i in range(20)]
    prior = dict(codes=codes,dates=days[:20],turnover=turnover,upper=deepcopy(turnover),
                 close=daily,reference=deepcopy(daily))
    state = dict(codes=codes,version=VERSION,date=days[19],mode="cash",remaining=0,targets=[])
    data = dict(prior=prior,codes=codes,sessions=days[:21],state=state)
    stamp = days[20]+"T10:00:00+08:00"
    quotes = {}
    closes = {}
    for key in SOURCES:
        anchor = 3.800 if key=="minute" else 3.801
        quotes[key] = dict(codes=codes,time=stamp,complete=True,bar_times=[stamp]*7,
                           close=[anchor]+[10.]*6,reference=[4.]+[10.]*6,volume=[1000]*7)
        closes[key] = [dict(day=days[20+j],code="510300",minute=240,close=[3.8,3.8,last][j],
                            reference=[4.,3.8,3.8][j]) for j in range(3)]
    return dict(data=data,calendar=days,through=days[-1],quotes=quotes,closes=closes)


class DualAnchorTest(unittest.TestCase):
    def test_equal_high_anchor(self):
        with self.assertRaisesRegex(ValueError,"confirmation conflict"):
            check_pair(**sample(3.801))

    def test_consensus(self):
        for price,expected in [(3.8,False),(3.802,True)]:
            args = sample(price)
            old = deepcopy(args)
            result = check_pair(**args)
            self.assertIs(result["confirmed"],expected)
            self.assertEqual(check_pair(**args),result)
            self.assertEqual(old,args)

    def test_no_early_or_missing(self):
        args = sample(3.802)
        args["through"] = args["calendar"][-2]
        with self.assertRaisesRegex(ValueError,"third close"):
            check_pair(**args)
        args = sample(3.802)
        args["closes"]["minute"].pop()
        with self.assertRaisesRegex(ValueError,"three closes"):
            check_pair(**args)
        args = sample(3.802)
        del args["closes"]["five"]
        with self.assertRaisesRegex(ValueError,"both sources"):
            check_pair(**args)

    def test_conflicting_closes_and_reference(self):
        args = sample(3.802)
        args["closes"]["minute"][2]["close"] = 3.803
        with self.assertRaisesRegex(ValueError,"close conflict"):
            check_pair(**args)
        args = sample(3.802)
        args["closes"]["minute"][0]["reference"] = 3.99
        with self.assertRaisesRegex(ValueError,"anchor mismatch"):
            check_pair(**args)

    def test_wrong_date(self):
        args = sample(3.802)
        args["closes"]["minute"][1]["day"] = args["through"]
        with self.assertRaisesRegex(ValueError,"wrong benchmark"):
            check_pair(**args)

    def test_first_signal(self):
        args = sample(3.802)
        args["quotes"]["five"]["close"][0] = 3.9
        with self.assertRaisesRegex(ValueError,"signal conflict"):
            check_pair(**args)

    def test_turnover_conflict(self):
        args = sample(3.802)
        for row in args["data"]["prior"]["turnover"]:
            row[1] = 0.
        with self.assertRaisesRegex(ValueError,"signal conflict"):
            check_pair(**args)

    def test_adjustment(self):
        args = sample(3.7)
        for key in SOURCES:
            args["closes"][key][2]["reference"] = 3.69
        self.assertTrue(check_pair(**args)["confirmed"])


if __name__=="__main__":
    unittest.main()
