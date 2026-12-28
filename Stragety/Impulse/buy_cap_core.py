"""Reduce simulated executions only, sharing the counter across sessions within a path. V248.md."""
from rematch_core import Router

CODE = "600176"
FIRST = "2026-06-09"
LAST = "2026-06-25"
CLEAR = "2026-06-30"
MODES = ("control", "day", "episode")


class PurchaseCap:
    def __init__(self, mode, rest):
        if mode not in MODES or rest not in (0, 10):
            raise ValueError("invalid scenario")
        self.mode = mode
        self.rest = rest
        self.used = 0
        self.limit = 100 if rest else 200
        self.day = FIRST if rest else "2026-06-10"

    def active(self, day, code, side):
        if code != CODE or side != 1:
            return False
        if self.mode == "episode":
            return FIRST <= day <= LAST
        return self.mode == "day" and self.day == day

    def __call__(self, window, early=False):
        assert window == self.rest
        return CappedRouter(window, self, early)


class CappedRouter(Router):
    def __init__(self, window, counter, early):
        super().__init__(window, early)
        self.counter = counter

    def affected(self, item):
        request = item["request"]
        return self.counter.active(str(self.day.date()), request[1], request[2])

    def available(self, t, item, remaining):
        if self.affected(item):
            return min(remaining, self.counter.limit-self.counter.used)
        return remaining

    def step(self, t, item, events):
        previous = item["qty"]
        super().step(t, item, events)
        if self.affected(item):
            self.counter.used += item["qty"]-previous
            assert 0 <= self.counter.used <= self.counter.limit
