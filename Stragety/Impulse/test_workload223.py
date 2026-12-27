"""Calendar burden includes non-triggers and a causal weekly reset."""
import unittest
from Impulse_v223_workload import workload


def example(day,stamp,codes):
    return dict(day=day,asof=stamp,codes=codes.split(),signal=False,target=[],hits=0)


class Workload(unittest.TestCase):
    def test_first_seen_by_asof_week(self):
        source = [example("2024-01-19","2024-01-03","A B"),
                  example("2024-01-22","2024-01-04","B C"),
                  example("2024-01-23","2024-01-05","A C"),
                  example("2024-01-24","2024-01-08","A C")]
        source[-1].update(signal=True,target=["C","D"],hits=1)
        rows = list(workload(source))
        self.assertEqual([r["first"] for r in rows],[2,1,0,2])
        self.assertEqual([r["new"] for r in rows],[2,1,1,0])
        self.assertEqual([r["cumulative"] for r in rows],[2,3,3,2])
        self.assertEqual(sum(r["signal_seen"] for r in rows),2)
        self.assertEqual(rows[-1]["miss"],1)
        self.assertEqual(rows[0]["append"],"A B")

    def test_duplicate_or_wrong_coverage(self):
        row = example("2024-01-19","2024-01-03","A A")
        with self.assertRaises(AssertionError):
            list(workload([row]))
        with self.assertRaises(AssertionError):
            list(workload([dict(row,codes=["A"],signal=True,target=["A"])]))
        row = dict(row,codes=["A"])
        with self.assertRaises(AssertionError):
            list(workload([row,row]))


if __name__=="__main__":
    unittest.main()
