# 离线合成核验 python Stragety/Impulse/test_journal174.py。无实盘入口，见V174.md。
from inspect import signature
import unittest
from paper_session_core import generate


class SimulationParameters(unittest.TestCase):
    def test_reject_unknown_rule_before_database(self):
        for rule in ("all",None,"buy"):
            with self.assertRaises(ValueError):
                generate(None,None,None,"limited",flat_rule=rule)

    def test_invalid_balance_before_database(self):
        for cash in (True,0,-1,float("inf"),float("nan"),"50000"):
            with self.assertRaises(ValueError):
                generate(None,None,None,"limited",capital=cash)

    def test_default(self):
        options = signature(generate).parameters
        self.assertEqual(options["capital"].default,30000)
        self.assertEqual(options["flat_rule"].default,"strict")


if __name__=="__main__":
    unittest.main()
