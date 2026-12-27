"""V230. List membership, order and historical window checks."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import pandas as pd
from change_limit_core import choices,plan
from paper_session_core import generate


class LimitChanges(unittest.TestCase):
    def test_outside_replaced_by_next_eligible(self):
        order = list("abcdefghij")
        result = choices(order,set("abceghx"))
        self.assertEqual(result,(list("abceg"),["d"],["g"],6))
        self.assertEqual(order,list("abcdefghij"))
        with self.assertRaises(AssertionError):
            choices(order,set("abcj"))
        with self.assertRaises(AssertionError):
            choices(order+["a"],set(order))

    def test_narrow_window_does_not_override_existing_one(self):
        with self.assertRaises(AssertionError):
            generate(None,None,{},"limited",formation_window=True,verified_listings=True)
        with self.assertRaises(AssertionError):
            generate(None,None,dict.fromkeys(range(1006)),"limited")
        with self.assertRaises(ValueError):
            generate(None,None,{},"limited",formation_window=1)

    def test_hold_frozen_until_next_event(self):
        dates = pd.bdate_range("2021-01-04",periods=2+3*44)
        m = SimpleNamespace(days=dates,pool="synthetic",codes=["510300"]+list("abcdefgh"))
        idx = dates[2:].strftime("%Y-%m-%d")
        log = pd.DataFrame(dict(mode="jump",left=[2,1,0]*44,picks="a b c d e"),index=idx)
        scope = {day:("prior",set("bcdefg")) for day in idx[3::3]}
        with patch("change_limit_core.eligible",return_value=list("abcdefgh")):
            schedule,targets,events = plan(m,log,"example",scope)
            self.assertEqual(targets.iloc[:3].values.tolist(),[list("abcde")]*3)
            self.assertEqual(targets.iloc[3:6].values.tolist(),[list("bcdef")]*3)
            self.assertEqual(schedule[idx[5]]["event"],idx[3])
            self.assertEqual(events[1]["added"],"f")
            log.at[idx[5],"picks"] = "b c d e f"
            with self.assertRaises(AssertionError):
                plan(m,log,"example",scope)
