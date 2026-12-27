# 离线合成核验 python Stragety/Impulse/test_shortlist195.py。见V195.md，无实盘接口。
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from observation_core import VERSION
from order_journal import apply,initialize
from paper_session_core import generate

CODES = ["510300","600570","000001","000002","600001","600002"]
DATES = ["2022-08-17","2022-08-18","2022-08-19"]


class Shortlist(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"account.db"
        self.kwargs = dict(day=DATES[0],positions={},targets=[],cash=50000.,calendar=DATES,
                           universe=CODES,stress=True,budget_policy="limited",stepped=True)

    def test_unpaired_retains_verified_state(self):
        initialize(self.path,listing_policy="verified",**self.kwargs)
        snapshot = dict(cash=50000.,positions={},sellable={},open_keys=[])
        for day,nxt in zip(DATES[:-1],DATES[1:]):
            state = apply(self.path,day,"seal",**snapshot)["state"]
            self.assertTrue(state["sealed"])
            signal = dict(date=nxt,codes=CODES,targets=[],remaining=0,mode="cash",version=VERSION)
            current = apply(self.path,day,"roll",account=dict(day=nxt,**snapshot),actions={},signal=signal)["state"]
            self.assertEqual(current["listing_policy"],"verified")
            self.assertEqual(current["locks"],{})

    def test_legacy_not_a_new_unpaired_option(self):
        for policy in ("legacy","unknown",True):
            with self.assertRaisesRegex(ValueError,"invalid listing policy"):
                initialize(self.path,listing_policy=policy,**self.kwargs)
            self.assertFalse(self.path.exists())

    def test_flag_is_boolean(self):
        with self.assertRaisesRegex(ValueError,"invalid listing flag"):
            generate(self.path,None,{},"limited",verified_listings="False")
        self.assertFalse(self.path.exists())


if __name__=="__main__":
    unittest.main()
