# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_priority285.py。V285.md。原池离线重复中断，同组内顺序不变。
from pathlib import Path

import pandas as pd

from check_repeated284 import Repeated, run as simulate
from main_data import ROOT
from observation_core import require


OUT = ROOT/"v285"


def sorted_batch(state, requests):
    if not requests or requests[0]["side"] != 1:
        return requests
    if not any(m.get("eligible") for m in state.get("window_misses", [])):
        return requests
    known = {o["code"] for o in state["orders"].values() if o["side"] == 1}
    return sorted(requests, key=lambda o: o["code"] in known)


class UntriedFirst(Repeated):
    def install(self):
        super().install()
        q = self.model
        propose = q.propose
        def changed(state, minute, quotes, cash, sellable):
            result = propose(state, minute, quotes, cash, sellable)
            return sorted_batch(state, result)
        q.propose = changed


def verify(frame, calls, priority):
    require(len(frame) == 56 and frame.day.is_unique and frame.common.all() and frame.settled.all(), "sessions")
    require(not calls.duplicated(["day", "start"]).any(), "second entered")
    ordered = calls.sort_values(["day", "start"])
    counts = {}
    for day, group in ordered.groupby("day"):
        first = {}
        waits = 0
        for row in group.itertuples():
            earlier = row.code in first
            first.setdefault(row.code, row.start)
            pending = set(str(row.skipped).split()) - set(first) if pd.notna(row.skipped) else set()
            if earlier and pending:
                waits += 1
        counts[day] = waits
        case = frame.loc[frame.day == day].iloc[0]
        require(case.latest_delay == max(first.values())-case["first"] and
                len(first) == 1+case.attempted, "first attempts")
    require(set(counts) == set(frame.day), "incomplete")
    require(sum(counts.values()) == (0 if priority else 16), "ordering")
    return frame.day.map(counts)


def load(where, priority):
    data = pd.read_csv(where/"repeated.csv")
    calls = pd.read_csv(where/"calls.csv", dtype={"code": str})
    data["held_up"] = verify(data, calls, priority)
    return data.set_index("day")


def compare(old, new):
    unchanged = ["phase", "mode", "first", "delayed", "end", "single_error", "single_cash"]
    pd.testing.assert_frame_equal(old[unchanged], new[unchanged], check_exact=True)
    fields = ["cuts", "attempted", "held_up", "latest_delay", "error", "cash_delta",
              "stranded", "shift", "lost", "changes", "missing"]
    pairs = old[unchanged].join(old[fields].add_prefix("old_")).join(new[fields].add_prefix("new_"))
    pairs["minutes_saved"] = old.latest_delay-new.latest_delay
    pairs["extra_abs"] = new.cash_delta.abs()-old.cash_delta.abs()
    pairs["extra_error"] = new.error-old.error
    return pairs


def passes(pairs):
    return (pairs.new_latest_delay.max() < pairs.old_latest_delay.max() and pairs.minutes_saved.ge(0).all()
            and pairs.new_attempted.ge(pairs.old_attempted).all() and pairs.new_lost.le(pairs.old_lost).all()
            and pairs.new_stranded.le(pairs.old_stranded).all() and pairs.new_shift.le(pairs.old_shift).all()
            and pairs.new_error.eq(0).sum() >= pairs.old_error.eq(0).sum())


def run():
    baseline = OUT/"control"
    simulate(baseline, Repeated)
    for name in ("calls", "repeated"):
        original = Path(__file__).with_name("V284_"+name+".csv")
        require(original.read_text(encoding="utf8") == (baseline/(name+".csv")).read_text(encoding="utf8"),
                "control differs")
    old = load(baseline, False)
    simulate(OUT, UntriedFirst)
    candidate = load(OUT, True)
    pairs = compare(old, candidate)
    pairs.to_csv(OUT/"paired.csv", float_format="%.6f")
    print(pairs.loc[pairs.old_held_up.gt(0), ["old_latest_delay", "new_latest_delay", "old_changes",
                                          "new_changes", "old_cash_delta", "new_cash_delta"]].to_string())
    print("pass", passes(pairs), "earlier", pairs.minutes_saved.gt(0).sum(),
          "same shares", pairs.new_error.eq(0).sum(), "cash median", pairs.new_cash_delta.abs().median())


if __name__ == "__main__":
    run()
