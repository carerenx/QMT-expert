# 离线测试 python Stragety/Impulse/test_outside144.py。检验成交额并列和逐股替换，见 V144.md 与 V145.md。
import unittest
from unittest.mock import patch
import pandas as pd
from outside_turnover_core import candidates,substitutes


class Outside(unittest.TestCase):
    def setUp(self):
        codes = ["%06d"%i for i in range(120)]
        self.top = codes[:105]
        self.other = codes[105:]
        self.f = pd.DataFrame(dict(index300=[True]*105+[False]*15,
                                   turnover=[1000]*105+[10]*15),index=codes).iloc[::-1]

    def build(self):
        with patch("outside_turnover_core.score_2020",return_value=pd.DataFrame(index=self.top)):
            return candidates(self.f)

    def test_equal_turnover_uses_code(self):
        groups = self.build()
        self.assertEqual(groups["top98"],self.top[:98])
        self.assertEqual(groups["turn7"],self.top[:98]+self.other[:7])
        self.assertEqual(groups["combined"],self.top)

    def test_only_outside_candidates(self):
        self.f.loc[self.other[-1],"turnover"] = 11
        self.assertEqual(self.build()["turn7"],self.top[:98]+self.other[:6]+self.other[-1:])

    def test_boundary_and_substitution(self):
        base = self.build()
        variants = substitutes(self.f,base)
        self.assertEqual(variants["next7"],self.top[:98]+self.other[7:14])
        for c in self.other[:7]:
            group = variants["omit_"+c]
            self.assertEqual(set(group)-set(base["turn7"]),{self.other[7]})
            self.assertEqual(set(base["turn7"])-set(group),{c})

    def test_insufficient_pool(self):
        base = self.build()
        with self.assertRaises(AssertionError):
            substitutes(self.f.drop(self.other[-2:]),base)


if __name__=="__main__":
    unittest.main()
