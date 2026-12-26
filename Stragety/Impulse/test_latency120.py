"""Offline scheduling tests. python Stragety/Impulse/test_latency120.py"""
import unittest
from Impulse_v120_latency import schedule,rotate


class Scheduling(unittest.TestCase):
    order = ["ETF","a","b","c","d"]
    switch = ["ETF","d","c","b","a"]

    def setUp(self):
        self.cost = {(c,k):1 for c in self.order for k in ("minute","five")}

    def test_three_workers(self):
        done = schedule(self.order,self.cost,False)
        self.assertEqual(done,dict(ETF=1,a=2,b=2,c=3,d=4))

    def test_switch_only_pending(self):
        done = schedule(self.order,self.cost,False,self.switch)
        self.assertEqual(done,dict(ETF=1,a=4,b=3,c=3,d=2))

    def test_no_lookahead(self):
        self.cost["ETF","five"] = 10
        base = schedule(self.order,self.cost,False)
        self.assertEqual(base,schedule(self.order,self.cost,False,self.switch))
        self.assertEqual(max(base.values()),10)
        self.assertEqual(max(schedule(self.order,self.cost,True).values()),13)
        self.assertEqual(rotate(self.order,self.cost,False,{"ETF","a"},self.switch).shape,(5,2))

    def test_missing_request(self):
        with self.assertRaises(KeyError):
            schedule(self.order,{},False)
        with self.assertRaises(ValueError):
            schedule(self.order,self.cost,False,self.switch[:-1])
