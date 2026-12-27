"""V224. Only branch from disposable, simulated orders."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
import numpy as np
import pandas as pd

from order_journal import apply
from rejection_experiment_core import branch,first_batches
import test_paired177 as fixture


class Counterfactual(unittest.TestCase):
    def setUp(self):
        self.case = fixture.PairedJournal()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.roll(1)
        self.day = fixture.DAYS[1]
        for minute in (40,41,41):
            apply(self.case.db,self.day,"minute",**fixture.tick(1,minute))
        self.path = self.case.db
        self.market = SimpleNamespace(days=pd.DatetimeIndex([self.day]),pool="fixture",codes=fixture.CODES,
                                      reference=np.full((1,7),10.),bars=np.zeros((1,241,7,6)))
        self.market.bars[:,:,:,3] = 10.
        self.market.bars[:,:,:,4] = 50000.

    def test_first_only_and_detached(self):
        saved = self.path.read_bytes()
        states = list(first_batches(self.path))
        self.assertEqual(len(states),1)
        state = states[0]
        old = deepcopy(state)
        result = branch(self.market,state,"strict","canceled")
        self.assertEqual((result["repeat"],result["most"],result["first_gap"]),(15,3,6))
        self.assertEqual(state,old)
        self.assertEqual(self.path.read_bytes(),saved)

    def test_quote_verification_retained(self):
        state = next(first_batches(self.path))
        self.market.reference[0,2] = 8.5
        with self.assertRaisesRegex(ValueError,"minute reference conflict"):
            branch(self.market,state,"strict","canceled")


if __name__=="__main__":
    unittest.main()
