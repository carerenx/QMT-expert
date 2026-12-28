"""V243. An offline counterfactual, with daily ceilings applied after each order was sent."""
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from annual_path_core import START, RESULTS
from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from intraday_risk_core import account_window, drawdown
from main_data import ROOT, times
from paired_replay_core import simulate
from rematch_core import Router
from selection_core import assemble_pool, calendar, market_cache
from supplement_report_core import equal

OUT = ROOT / "v243"
CODE = "002044"
OPEN = "2026-01-07"
PREVIOUS = "2026-01-06"
DAYS = ("2026-01-12", "2026-01-13", "2026-01-14")
CLEAR = "2026-01-15"
GROUPS = ("d12", "d13", "d14", "daily")
QUOTAS = tuple(range(0, 2801, 100))


class ExitCapRouter(Router):
    def __init__(self, window, *, early, group, quota):
        super().__init__(window, early=early)
        if group not in GROUPS or type(quota) is not int or quota not in QUOTAS:
            raise ValueError("invalid V243 experiment")
        self.group = group
        self.quota = quota

    def available(self, t, item, remaining):
        _, code, side, _, _ = item["request"]
        day = str(self.day.date())
        if day not in DAYS or code != CODE or side != -1:
            return remaining
        j = self.indices[code]
        bar = self.m.bars[self.i, t, j]
        reference = self.m.reference[self.i, j]
        if bar[1] != bar[2] or bar[3]/reference-1 <= .045:
            return remaining
        cap = self.quota if self.group in ("daily", "d"+day[-2:]) else 0
        # One instance per session. A canceled order still consumes its actual executions.
        used = -sum(x[4] for x in self.trades if x[1] == CODE and x[4] < 0)
        assert 0 <= used <= cap
        return min(remaining, cap-used)


def read(folder, label):
    return pd.read_csv(folder / (label+".csv"), dtype={"code": str}, keep_default_na=False,
                       float_precision="round_trip")


def grid_for(first, end):
    dates = calendar()
    return times(dates).to_numpy().reshape(-1, 241)[(dates >= first) & (dates <= end)]


def arrays(m, cache, marks, grid, folder, logs, cash):
    goals = pd.DataFrame([s.split() if s else ["cash"]*5 for s in logs.picks], index=logs.day)
    data, _ = account_window(m.pool, cache, marks, m.days, grid, folder, goals, cash)
    return data["nav"]


def load(group):
    folder = OUT / group / "checks"
    folder.mkdir(parents=True, exist_ok=True)
    codes = pd.read_csv(BASE / "members.csv", dtype=str).original.dropna().tolist()
    assert len(codes) == len(set(codes)) == 105 and CODE in codes
    marks = {}
    cache, days = market_cache(codes, folder, marks)
    assert len(days) == 1437 and set(marks) == set(cache) == set(codes) | {"510300"}
    m = assemble_pool("original", codes, cache, days)
    source = RESULTS / "original" / "strict"
    daily = read(source, "daily").set_index("day")
    log = read(source, "minutes")
    assert settled(daily.loc[PREVIOUS]) and not daily.at[PREVIOUS, "waiting"]
    assert daily.index[daily.index.get_loc(PREVIOUS)+1] == OPEN
    assert daily.index[-1] == CUTOFF and log.day.iloc[0] == START
    nav = arrays(m, cache, marks, grid_for(START, CUTOFF), source, log, CAPITAL)
    np.testing.assert_allclose(nav[240::241], daily.nav, atol=1e-6, rtol=0)
    prefix = nav[:daily.index.get_loc(OPEN)*241]
    opening = daily.at[PREVIOUS, "cash"]
    equal(prefix[-1], opening)
    return m, cache, marks, prefix, float(opening), log[log.day >= OPEN].reset_index(drop=True), grid_for(OPEN, CUTOFF)


def endpoint(dest, rule):
    reference = RESULTS / "original" / rule
    for label in ("daily", "orders", "fills", "minutes"):
        prior = read(reference, label)
        field = "day" if "day" in prior else "date"
        prior = prior.loc[prior[field] >= OPEN].reset_index(drop=True)
        actual = read(dest, label)
        if label == "minutes":
            assert actual.flat_rule.eq("sell").all() and prior.flat_rule.eq(rule).all()
            actual["flat_rule"] = rule
        pd.testing.assert_frame_equal(actual, prior, check_exact=True, check_dtype=False)


def run_case(inputs, group, quota):
    m, cache, marks, prefix, opening, log, grid = inputs
    folder = OUT / group / str(quota)
    folder.mkdir(parents=True, exist_ok=True)
    factory = partial(ExitCapRouter, group=group, quota=quota)
    with TemporaryDirectory(dir=folder) as tmp:
        data = simulate(Path(tmp) / "paper.db", m, "sell", OPEN, capital=opening,
                        through=CUTOFF, router_factory=factory)
    for name, frame in data.items():
        frame.to_csv(folder / (name+".csv"), index=False)
    if quota == 0:
        endpoint(folder, "strict")
    if quota == 2800 and group in ("daily", "d12"):
        endpoint(folder, "sell")
    current = data["minutes"]
    columns = ["day", "mode", "left", "picks", "positive", "decide", "exposure"]
    pd.testing.assert_frame_equal(log[columns], current[columns], check_exact=True, check_dtype=False)
    daily = data["daily"].set_index("day")
    assert settled(daily.loc[CLEAR]) and settled(daily.loc[CUTOFF])
    nav = arrays(m, cache, marks, grid, folder, current, opening)
    np.testing.assert_allclose(nav[240::241], daily.nav, atol=1e-6, rtol=0)
    fills = data["fills"]
    stock = fills[(fills.code == CODE) & (fills.date <= CLEAR)]
    assert stock[stock.qty > 0].qty.tolist() == [2800] and stock.qty.sum() == 0
    exits = stock[stock.qty < 0]
    assert exits.date.isin(pd.to_datetime([*DAYS, CLEAR])).all()
    sales = {"sold"+d[-2:]: int(-exits.loc[exits.date == pd.Timestamp(d), "qty"].sum()) for d in (*DAYS, CLEAR)}
    proceeds = -(exits.qty * exits.price + exits.fee).sum()
    return dict(group=group, quota=quota, **sales, proceeds=proceeds, sale_fee=exits.fee.sum(),
                clear=daily.at[CLEAR, "cash"], cash=daily.at[CUTOFF, "cash"],
                dd=drawdown(np.r_[CAPITAL, prefix, nav])[3], tail_dd=drawdown(np.r_[opening, nav])[3],
                orders=len(data["orders"]), fills=len(fills), fees=fills.fee.sum(),
                missing=daily.missing.sum(), stranded=daily.stranded.sum())
