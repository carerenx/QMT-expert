# 离线合成检查 python Stragety/Impulse/test_replace141.py。见 V141.md。
import unittest
import pandas as pd
from replacement_core import replace,leaders


class Replacement(unittest.TestCase):
    def test_prior_ranking(self):
        data = pd.DataFrame(dict(day=["2023-12-20","2023-12-22","2024-01-03"],
                                 code=["000001","000002","000002"],logpart=[.2,.1,1.]))
        self.assertEqual(leaders(data,"2023-12-31"),["000001","000002"])
        self.assertEqual(leaders(data,"2024-01-03"),["000002","000001"])

    def test_new_events_only(self):
        ranking = list("ABCDEFG")
        events = {"2023-12-29":ranking,"2024-01-04":ranking}
        labels = {d:dict(event=e,mode="jump",targets=tuple(ranking[:5])) for d,e in
                  [("2024-01-02","2023-12-29"),("2024-01-04","2024-01-04"),("2024-01-05","2024-01-04")]}
        plans,changes = replace(labels,events,{"A","D"},"2024-01-01")
        self.assertEqual(list(plans.iloc[0]),list("ABCDE"))
        self.assertEqual(list(plans.iloc[1]),list("BCEFG"))
        self.assertEqual(list(plans.iloc[2]),list("BCEFG"))
        self.assertEqual(len(changes),1)
        self.assertEqual(changes[0]["added"],"F G")
        with self.assertRaisesRegex(ValueError,"incomplete"):
            replace(labels,events,set("ABC"),"2024-01-01")

    def test_no_exclusion(self):
        labels = {"2024-01-02":dict(event=None,mode="cash",targets=())}
        plans,changes = replace(labels,{},set(),"2024-01-01")
        self.assertEqual(plans.iloc[0].tolist(),["cash"]*5)
        self.assertFalse(changes)


if __name__=="__main__":
    unittest.main()
