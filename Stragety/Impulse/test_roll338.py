# -*- coding: utf-8 -*-
# python -m unittest discover -s Stragety/Impulse -p test_roll338.py
# V338.md。合成时钟，检查到期、空等、漏轮及未来信号隔离。
from unittest import TestCase

from roll338 import choices


def apply(sequence, miss=-1):
    days = [str(n) for n in range(len(sequence))]
    modes = {"d": "dip", "j": "jump", ".": "cash"}
    signals = {i: (modes[c], [] if c == "." else list("abcde")) for i, c in enumerate(sequence)}
    return [int(k) for k in choices(days, signals, str(miss))]


class Roll(TestCase):
    def test_cash_cannot_chain(self):
        self.assertEqual(apply("j"*20), [])

    def test_only_at_expiry(self):
        self.assertEqual(apply("d"+"j"*11), [])
        self.assertEqual(apply("d"+"j"*12), [12])
        self.assertEqual(apply("d"+"."*12+"j"), [])

    def test_propagates_omission(self):
        sequence = "d"+"j"*18
        self.assertEqual(apply(sequence), [12, 15, 18])
        self.assertEqual(apply(sequence, 15), [12])
        self.assertEqual(apply(sequence, 12), [])

    def test_wait_still_blocks(self):
        self.assertEqual(apply("jd"+"."*11+"j"), [])
        self.assertEqual(apply("j..d"+"."*11+"j"), [15])

    def test_no_future_input(self):
        sequence = "d"+"j"*12+"..jdjd"+"."*11+"jj"
        full = apply(sequence)
        for n in range(len(sequence)):
            self.assertEqual(apply(sequence[:n]), [i for i in full if i < n])
