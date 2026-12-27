# 离线合成测试 python Stragety/Impulse/test_first165.py。无实盘入口，见 V165.md。
import unittest
import numpy as np
from first_budget_core import snapshot
from buffered_core import batch
from order_guard import start

DAY = "2025-11-24"
CODES = ["600000","600001","600002","600003","600004"]


def compare(prices,volumes,ratio):
    bars = np.zeros((5,6))
    bars[:,3] = prices
    bars[:,4] = volumes
    quotes = {code:dict(code=code,day=DAY,minute=39,reference=float(price),close=float(price),volume=float(vol))
              for code,price,vol in zip(CODES,prices,volumes)}
    stats,_ = snapshot(bars,prices,ratio,30000.)
    for offset in (-.02,.02):
        cash = float(stats["bound"]+offset)
        state = start(DAY,cash,{},CODES,True)
        result,orders = batch(state,41,CODES,quotes,exposure=ratio,entry_cap=.25)
        expected,items = snapshot(bars,prices,ratio,cash)
        assert (expected["affordable"]==5)==(offset>0)
        assert len(orders)==expected["ready"]
        for code,item in zip(CODES,items):
            assert abs(result["budget"][code]-item["allowed"])<1e-5
            assert (code in {order[1] for order in orders})==item["ready"]
    return stats


class FirstTest(unittest.TestCase):
    def test_uniform_and_irregular(self):
        rng = np.random.default_rng(165)
        volumes = np.full(5,20000.)
        for ratio in [.5,1.]:
            for _ in range(80):
                prices = rng.integers(315,8990,5)/100.
                compare(prices,volumes,ratio)
            equal = compare(np.full(5,10.),volumes,ratio)
            self.assertAlmostEqual(equal["bound"],equal["equal"])

    def test_single_cap_and_volume(self):
        prices = np.array([60.,10.,10.,10.,10.])
        volumes = np.full(5,20000.)
        normal = compare(prices,volumes,1.)
        self.assertEqual(normal["bound"],normal["single"])
        volumes[1] = 9999.
        thin = compare(prices,volumes,1.)
        self.assertEqual(thin["bound"],normal["bound"])
        self.assertLess(thin["ready"],5)
        volumes[1] = 0.
        zero = compare(prices,volumes,1.)
        self.assertGreater(zero["bound"],normal["bound"])
        self.assertEqual(zero["equal"],zero["bound"])

    def test_unusable_prices(self):
        bars = np.ones((5,6))
        bars[2,3] = np.nan
        with self.assertRaises(AssertionError):
            snapshot(bars,np.ones(5),.5,30000.)


if __name__=="__main__":
    unittest.main()
