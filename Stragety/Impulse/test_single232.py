"""V232 checks for tests independent of known membership."""
import unittest
from single_watch_core import build,ordered


class SingleWatch(unittest.TestCase):
    def test_staged_and_equal_work(self):
        codes = list("abcdefghijklmnopqrs")
        first = dict(dip=codes,jump=codes)
        late = dict(dip=codes[::-1],jump=codes)
        queues = build(first,late)
        self.assertEqual(queues["start"],codes[:7])
        self.assertEqual(queues["update"],codes[:7]+codes[::-1][:10])
        self.assertEqual(len(queues["update"]),len(queues["equal"]))
        self.assertEqual(len(queues["late"]),7)
        self.assertEqual(queues["late"],queues["equal"][:7])

    def test_same_score_tie_and_invalid_input(self):
        codes = list("abcdefghijkl")
        ranks = dict(dip=codes[::-1],jump=codes)
        self.assertEqual(ordered(ranks)[:4],list("albk"))
        with self.assertRaises(AssertionError):
            ordered(dict(ranks,dip=codes[:-1]+["a"]))
        with self.assertRaises(AssertionError):
            build(ranks,dict(ranks,jump=codes[::-1]))
