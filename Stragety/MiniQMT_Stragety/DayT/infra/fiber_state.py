"""Portable JSON checkpoint for the v0652 FiberCycle state machine.

The live entry hard-codes live_cycle() through 2026-12-15. This module lets an operator
save/restore an equivalent state, advance it from completed daily bars, and report where
the automatic arm decision and the fixed exit line stand — the one structural risk the
2026-12 review called out: the unactivated phase has no stop.
"""
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from Stragety.MiniQMT_Stragety.DayT import DayT_v0652_FiberCycle as v0652

SCHEMA = 1
CST = timezone.utc


def _finite(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError('non-numeric value')
    if not math.isfinite(float(value)):
        raise ValueError('non-finite value')
    return value


def dump(cycle):
    return dict(
        schema=SCHEMA,
        day=cycle.day,
        previous=_finite(cycle.previous),
        peak=_finite(cycle.peak),
        invested=bool(cycle.invested),
        last_order_day=cycle.last_order_day,
        closes=[_finite(x) for x in cycle.closes],
        parameters=list(cycle.parameters),
        saved_at=datetime.now(CST).isoformat(),
    )


def load(path):
    payload = json.loads(Path(path).read_text(encoding='utf-8'))
    if payload.get('schema') != SCHEMA:
        raise ValueError('unknown checkpoint schema')
    return restore(payload)


def restore(payload):
    if payload.get('schema') != SCHEMA:
        raise ValueError('unknown checkpoint schema')
    cycle = v0652.FiberCycle(tuple(payload.get('parameters', v0652.PARAMETERS)))
    cycle.day = str(payload['day'])
    cycle.previous = float(payload['previous'])
    cycle.peak = float(payload['peak'])
    cycle.invested = bool(payload['invested'])
    cycle.last_order_day = str(payload.get('last_order_day', ''))
    closes = payload.get('closes', [])
    if len(closes) > cycle.closes.maxlen:
        closes = closes[-cycle.closes.maxlen:]
    cycle.closes.extend(float(x) for x in closes)
    return cycle


def save(cycle, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(dump(cycle), indent=1), encoding='utf-8')
    temporary.replace(path)
    return path


def advance(cycle, closes, dividends=None):
    """Replay completed daily closes into a cycle; throws on gaps and repeated dates."""
    dividends = dividends or {}
    for day, close in closes:
        dividend = float(dividends.get(str(day), 0.))
        cycle.close_session(str(day), float(close), dividend)
    return cycle


def state_view(cycle):
    """Plain-language position of the strategy, including the unactivated caveat."""
    closes = list(cycle.closes)
    if not closes:
        return dict(day=cycle.day, invested=cycle.invested, armed=bool(cycle.peak),
                    note='empty history')
    lowest = min(closes)
    arm = lowest * (1 + cycle.parameters[1])
    if cycle.peak:
        exit_line = cycle.peak * (1 - cycle.parameters[2])
        return dict(day=cycle.day, invested=cycle.invested, armed=True,
                    peak=cycle.peak, exit_line=exit_line,
                    note='tracking active; exit line derived from the trailing peak')
    return dict(day=cycle.day, invested=cycle.invested, armed=False,
                latest=closes[-1], arm_level=arm,
                exit_line=None,
                note='unactivated: no stop until close >= arm_level or a new peak is tracked')


def load_or_checkpoint(path, fallback):
    """Prefer a saved runs state; otherwise seed from the hard-coded checkpoint."""
    path = Path(path)
    if path.exists():
        return load(path), True
    cycle = fallback()
    save(cycle, path)
    return cycle, False
