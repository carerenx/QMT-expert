"""Offline checks for V256 revision comparisons."""
from copy import deepcopy
import unittest

import pandas as pd

from check_revision256 import contrasts, revise


def inputs():
    records = {}
    for index in (38, 39):
        rows = []
        for age in (2, 3):
            for code in ("510300", "000001"):
                q = dict(label=str(1000+index-30+2-age), close="10.0", volume=75000, turnover="750000",
                         lots=7, buy="10.10", sell="9.90")
                rows.append(dict(code=code, age=age, early=q, final=deepcopy(q), changed=[]))
        records[index] = dict(differences=rows)
    return records


def frame():
    return pd.DataFrame([dict(mode=mode, age=age, code=str(c), version=v, slot=10000., limit=10., capacity=1000,
                              affordable=900, qty=900, submitted=True)
                         for mode in ("dip", "jump") for age in (2, 3) for v in ("t08", "t09", "next_day")
                         for c in range(5)])


class TestRevision(unittest.TestCase):
    def test_unchanged_next_minute_vs_current_minute(self):
        rows = inputs()
        stock = rows[38]["differences"][1]
        stock["final"].update(volume=91000, lots=9)
        stock["changed"] = ["volume", "lots"]
        result = revise(rows, ["510300", "000001"])
        self.assertEqual(len(result), 4)
        self.assertEqual(result.volume.sum(), 1)
        self.assertEqual(result[result.received == "1009"].lots.sum(), 0)

    def test_wrong_label_or_missing_sample(self):
        for bad in ["label", "age", "missing", "changed"]:
            rows = inputs()
            stock = rows[39]["differences"][1]
            if bad == "label":
                stock["final"]["label"] = "1008"
            elif bad == "age":
                stock["age"] = 4
            elif bad == "missing":
                del rows[38]
            else:
                stock["changed"] = ["lots"]
            with self.assertRaises(ValueError):
                revise(rows, ["510300", "000001"])

    def test_single_10_09_quote_not_counted_twice(self):
        x = frame()
        x.loc[(x.age == 2) & (x.version == "next_day") & (x["mode"] == "dip"), "qty"] = 800
        report = contrasts(x)
        self.assertEqual(len(report), 6)
        self.assertEqual(report.qty.sum(), 5)
        self.assertEqual(report.loc[report.age == 2, "received"].tolist(), [1009, 1009])
        self.assertEqual(report.loc[report.age == 2, "label"].tolist(), [1009, 1009])

    def test_wrong_duplicate_and_missing(self):
        x = frame()
        with self.assertRaises(ValueError):
            contrasts(x.iloc[:-1])
        x.loc[0, "limit"] = 11.
        with self.assertRaises(ValueError):
            contrasts(x)


if __name__ == "__main__":
    unittest.main()
