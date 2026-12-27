# 离线合成核验 python Stragety/Impulse/test_switch173.py。无实盘入口，见V173.md。
import unittest
from switch_core import combinations_of_switches,breakdown,cross


class SwitchTest(unittest.TestCase):
    def test_no_change(self):
        old = set("abcde")
        self.assertEqual(combinations_of_switches(old,old),{0:old})
        self.assertEqual(breakdown([],{0:.7}),[])

    def test_restore_and_remove(self):
        groups = combinations_of_switches(set("abcde"),set("abcdf"))
        self.assertEqual(groups[1],set("abcd"))
        self.assertEqual(groups[2],set("abcdef"))
        self.assertEqual(groups[3],set("abcdf"))

    def test_interaction(self):
        items = breakdown(["a","b"],{0:0,1:1,2:3,3:8})
        self.assertEqual([x["average"] for x in items],[3,5])
        self.assertEqual([x["worst"] for x in items],[1,3])
        self.assertEqual([x["best"] for x in items],[5,7])
        result = cross({"strict":(0,1),"sell":(3,8)})
        self.assertEqual(result["list_effect"],3)
        self.assertEqual(result["exec_effect"],5)
        self.assertEqual(result["interaction"],4)


if __name__=="__main__":
    unittest.main()
