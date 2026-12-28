"""V237. A change must be confined to the overlapping label."""
from copy import deepcopy
import unittest
from overlap_check_core import snapshots,replace_overlap


def examples():
    records = {}
    for t in (38,39):
        samples = [dict(label=f"10{j-30:02d}",reference="10",close=str(t)) for j in (t-1,t)]
        records[t] = dict(record=dict(quotes={"S":dict(samples=samples)}))
        records[t]["differences"] = [dict(age=3-j,code="S",early=deepcopy(s),final=dict(s,close="50"))
                                     for j,s in enumerate(samples)]
    return records


class Overlap(unittest.TestCase):
    def test_replace_only_first_or_second(self):
        for age in (2,3):
            data = examples()
            saved = deepcopy(data)
            before = snapshots(data,age,["S"])
            result = replace_overlap(before,data,age)
            self.assertEqual(data,saved)
            self.assertEqual(before,snapshots(data,age,["S"]))
            self.assertEqual([k for k in before if result[k]!=before[k]],[38+age])
            self.assertEqual(result[38+age]["S"]["label"],"1008")
            self.assertEqual(result[38+age]["S"]["close"],"39" if age==2 else "38")

    def test_wrong_day_reference_or_minute(self):
        for field in ("reference","label"):
            data = examples()
            before = snapshots(data,2,["S"])
            data[39]["record"]["quotes"]["S"]["samples"][0][field] = "8"
            with self.assertRaises(ValueError):
                replace_overlap(before,data,2)

    def test_close_match_and_duplicate(self):
        data = examples()
        self.assertEqual(snapshots(data,3,["S"],True)[41]["S"]["close"],"50")
        data[39]["differences"].append(data[39]["differences"][0])
        with self.assertRaises(ValueError):
            snapshots(data,3,["S"],True)
