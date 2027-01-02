# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_extend340.py
# V340.md。延迟起算、共同结清和冻结引擎隔离。
from unittest import TestCase

import continuous315 as core
from extend340 import bind, common, postpone
from roll338 import choices


class Extend(TestCase):
    def test_gate(self):
        days = ["20210104", "20210105", "20210106", "20210107", "20210108", "20210111"]
        source = {i: ("jump", list("abcde")) for i in range(len(days))}
        signals = postpone(days, source, "20210106")
        self.assertEqual(signals[1], ("cash", []))
        self.assertEqual(signals[2], source[2])
        self.assertEqual(source[0][0], "jump")
        self.assertFalse(choices(days, signals))

    def test_shared_last(self):
        books = {1: [dict(clear=x) for x in (True, True, False, True)],
                 2: [dict(clear=x) for x in (True, False, True, True)]}
        self.assertEqual(common(books, 2), 0)
        self.assertEqual(common(books, 3), 3)

    def test_local_binding(self):
        for func in (core.metrics, core.replay):
            other = bind(func, "20210104")
            self.assertIs(other.__code__, func.__code__)
            self.assertEqual(other.__defaults__, func.__defaults__)
            self.assertEqual(other.__globals__["START"], "20210104")
            self.assertEqual(func.__globals__["START"], "20220104")
