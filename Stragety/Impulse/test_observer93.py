# 独立离线测试：python Stragety/Impulse/test_observer93.py。只需NumPy；不访问外部行情和账户。见V93.md。
from datetime import date,timedelta
import unittest
from Impulse_v93_observer import observe,VERSION


class ObserverTests(unittest.TestCase):
    def setUp(self):
        codes = ["510300"]+[str(i) for i in range(600001,600007)]
        start = date(2024,3,1)
        dates = [start+timedelta(days=i) for i in range(30)]
        sessions = [day.isoformat() for day in dates if day.weekday()<5][:21]
        stamp = sessions[-1]+"T10:00:00+08:00"
        self.prior = dict(dates=sessions[:-1],codes=codes,close=[[10.]*7 for _ in range(20)],
                          reference=[[10.]*7 for _ in range(20)],turnover=[[1e8]*7 for _ in range(20)])
        self.state = dict(date=sessions[-2],targets=[],mode="cash",remaining=0,version=VERSION,codes=codes)
        self.quote = dict(time=stamp,bar_times=[stamp]*7,codes=codes,complete=True,close=[10.]*7,
                          volume=[100]*7,reference=[10.]*7)
        self.args = dict(prior=self.prior,state=self.state,quote=self.quote,codes=codes,sessions=sessions)

    def test_no_move(self):
        self.assertEqual(observe(**self.args)["state"]["targets"],[])

    def test_prioritize_dip_even_if_jump(self):
        self.prior["close"][-6][0] = 9.1
        self.quote["close"][0] = 10.3
        self.prior["close"][-1][-1] = 10.8
        result = observe(**self.args)["state"]
        self.assertEqual(result["mode"],"dip")
        self.assertEqual(result["remaining"],11)
        self.assertEqual(result["targets"][0],"600006")

    def test_jump_uses_older_returns(self):
        self.quote["close"][0] = 10.3
        self.prior["close"][9][-1] = 10.5
        self.prior["close"][10][-2] = 10.9
        state = observe(**self.args)["state"]
        self.assertEqual(state["targets"],["600006","600001","600002","600003","600004"])
        self.assertEqual(state["remaining"],2)

    def test_exclusions(self):
        self.quote["close"][0] = 10.3
        self.quote["volume"][1] = 0
        self.quote["close"][2] = 11.
        self.quote["reference"][3:5] = [3.,90.]
        self.quote["close"][3:5] = [3.,90.]
        for row in self.prior["turnover"]:
            row[5] = 99999999.
        self.assertEqual(observe(**self.args)["state"]["targets"],["600006"])

    def test_hold_does_not_erase_zero_volume(self):
        self.state.update(mode="jump",remaining=1,targets=["600005"])
        self.quote["volume"][5] = 0
        self.quote["close"][0] = 9.5
        result = observe(**self.args)
        self.assertEqual(result["halted_targets"],["600005"])
        self.assertEqual(result["state"]["remaining"],0)
        self.assertEqual(result["state"]["mode"],"jump")
        self.assertEqual(self.state["remaining"],1)

    def test_expiry(self):
        self.state.update(mode="jump",remaining=0,targets=["600005"])
        self.assertEqual(observe(**self.args)["state"]["mode"],"cash")

    def test_bad_state(self):
        self.state.update(mode="jump",remaining=3,targets=["600001"])
        with self.assertRaises(ValueError):
            observe(**self.args)

    def test_stale_one_name(self):
        self.quote["bar_times"][-1] = self.quote["time"].replace("10:00","09:59")
        with self.assertRaises(ValueError):
            observe(**self.args)


if __name__=="__main__":
    unittest.main()
