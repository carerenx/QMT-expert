"""The detached evidence check must not accept a successful or different forward session."""
import unittest
from Impulse_v238_partial import DAY,PARENT,verify_status


class Partial(unittest.TestCase):
    def setUp(self):
        self.obs = dict(assessment="consistent_observation",day=DAY,stage="morning",
                        review=[],mode="cash",targets=[])
        self.case = dict(status="missed",read_only=True,next_day=DAY,next_stage="close",
                         parent=PARENT,stages=[self.obs])

    def test_only_missed_close(self):
        self.assertEqual(verify_status(2,self.case),self.obs)
        with self.assertRaises(ValueError):
            verify_status(0,self.case)
        for changed in (dict(next_stage="morning"),dict(parent="x"),dict(status="waiting"),
                        dict(stages=[]),dict(read_only=False),dict(status="needs_review")):
            with self.assertRaises(ValueError):
                verify_status(2,dict(self.case,**changed))

    def test_reject_unexpected_signal_or_pending_questions(self):
        for changed in (dict(mode="dip"),dict(targets=["X"]),dict(review=["X"]),dict(day="2026-12-29")):
            with self.assertRaises(ValueError):
                verify_status(2,dict(self.case,stages=[dict(self.obs,**changed)]))
