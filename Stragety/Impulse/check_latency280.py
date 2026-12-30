# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_latency280.py。合成时钟边界复核，见V280.md。
# 仅使用内存替身和临时目录，记录请求到达时间。不连接交易端，不模拟后续成交。
from datetime import datetime, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from check_timer280 import OUT, TimerCounter, clock
from observation_core import require
from test_timer280 import fixture

CASES = ("control", "decision", "snapshot", "journal", "return")


def boundary(counter, case):
    require(case in CASES, "unknown clock case")
    counter.reset(20)
    q = counter.model
    received = []
    times = []
    tick = counter.get_full_tick
    replace = q.os.replace
    counter.pulse(6)

    def advance():
        counter.now += timedelta(seconds=1)

    def delayed_tick(symbols):
        result = tick(symbols)
        if (case == "decision" and counter.t == 33) or (case == "snapshot" and counter.t == 41):
            advance()
        return result

    def delayed_replace(src, dst):
        replace(src, dst)
        if case == "journal" and counter.t == 41 and not times and len(counter.read_state()["orders"]) == 1:
            advance()

    def accept(op, kind, account, symbol, price_type, price, qty, name, quick, key, context):
        require(account == "mock" and context is counter and op == 23, "simulation only")
        order = counter.read_state()["orders"][key]
        require(order["code"] == symbol[:6] and order["qty"] == qty, "journal mismatch")
        received.append(order["price_check"]["status"])
        times.append(counter.now)
        if case == "return" and len(times) == 1:
            advance()

    counter.get_full_tick = delayed_tick
    q.os.replace = delayed_replace
    q.passorder = accept
    # The fixture serves the 10:00 label throughout the decision window. The timer reads the wall clock.
    counter.t = 33
    counter.now = clock(counter.today, 35, 59)
    q.pulse_timer(counter)
    error = q._RUNTIME.get("error", "")
    state = json.loads(counter.ledger.read_bytes()) if counter.ledger.exists() else {}
    captured = state.get("captured")
    cutoff = clock(counter.today, 36, 0)
    on_time = bool(captured and datetime.fromisoformat(captured) < cutoff)
    if state and not error:
        counter.pulse(40)
        counter.t = 41
        counter.now = clock(counter.today, 41, 59)
        q.pulse_timer(counter)
        error = q._RUNTIME.get("error", "")
        state = json.loads(counter.ledger.read_bytes())
    return dict(case=case, captured=captured, on_time=on_time, sent=len(times),
                after_minute=sum(t >= clock(counter.today, 42, 0) for t in times),
                flagged=received.count("late"), recorded=len(state.get("orders", {})),
                first=times[0].strftime("%H:%M:%S") if times else "",
                last=times[-1].strftime("%H:%M:%S") if times else "", error=error)


def compare(create=TimerCounter):
    rows = []
    for case in CASES:
        with TemporaryDirectory() as directory:
            rows.append(boundary(create(fixture(), Path(directory)), case))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    frame = compare()
    frame.to_csv(OUT/"latency.csv", index=False)
    print(frame.to_string(index=False))
