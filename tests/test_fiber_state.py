import json
from pathlib import Path

import pandas as pd
import pytest

from Stragety.MiniQMT_Stragety.DayT import DayT_v0652_FiberCycle as v0652
from Stragety.MiniQMT_Stragety.DayT.infra import fiber_state as fs


def checkpoint():
    cycle = v0652.FiberCycle()
    for i in range(79):
        cycle.close_session(f'{i:03}', 100.)
    cycle.close_session('079', 181.)
    return cycle


def test_round_trip_preserves_state():
    cycle = checkpoint()
    path = Path('tmp_state_test.json')
    try:
        fs.save(cycle, path)
        loaded = fs.load(path)
        assert loaded.day == cycle.day
        assert loaded.previous == cycle.previous
        assert loaded.peak == cycle.peak
        assert loaded.invested == cycle.invested
        assert list(loaded.closes) == list(cycle.closes)
    finally:
        path.unlink(missing_ok=True)


def unarmed_checkpoint():
    cycle = v0652.FiberCycle()
    for i in range(79):
        cycle.close_session(f'{i:03}', 100.)
    cycle.close_session('079', 150.)
    return cycle


def test_state_view_reports_unarmed_risk():
    cycle = unarmed_checkpoint()
    view = fs.state_view(cycle)
    assert view['armed'] is False
    assert view['exit_line'] is None
    assert view['arm_level'] == pytest.approx(min(cycle.closes) * 1.8)


def test_state_view_after_arming_reports_exit_line():
    cycle = checkpoint()
    cycle.close_session('080', 200.)
    view = fs.state_view(cycle)
    assert view['armed'] is True
    assert view['exit_line'] == pytest.approx(200. * .825)


def test_advance_replays_into_cycle():
    cycle = v0652.FiberCycle()
    fs.advance(cycle, [(f'{i:03}', 100.) for i in range(79)])
    fs.advance(cycle, [('079', 181.), ('080', 200.)])
    assert cycle.day == '080' and cycle.peak > 0


def test_dump_rejects_non_finite():
    cycle = checkpoint()
    cycle.previous = float('nan')
    with pytest.raises(ValueError):
        fs.dump(cycle)
