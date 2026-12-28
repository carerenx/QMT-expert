"""V242. Switch dated universes only when an account is already fully settled."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from annual_additions_core import METHODS, OUTPUT, YEARS, freeze
from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from intraday_risk_core import account_window, drawdown
from main_data import ROOT
from paired_replay_core import simulate
from selection_core import assemble_pool, calendar
from subset_effect_core import DEST, choices

RESULTS = ROOT / "v242"
START = "2022-01-04"
NAMES = METHODS + ("core98", "original")


def schedule(name):
    groups, extras = choices()
    score = pd.read_csv(OUTPUT / "scores.csv", dtype={"code": str})
    selected = freeze(score, extras)
    fixed = pd.read_csv(BASE / "members.csv", dtype=str).original.dropna().tolist()
    assert sorted(fixed) == fixed and len(fixed) == len(set(fixed)) == 105
    masks = {}
    for y in YEARS:
        masks[y] = dict(selected[y], core98=0, original=-1)[name]
    groups[-1] = set(fixed)
    dates = calendar()
    active = dates[(dates.year >= 2022) & (dates <= CUTOFF)]
    assert str(active[0].date()) == START and str(active[-1].date()) == CUTOFF
    runs = []
    for year in YEARS:
        year_days = active[active.year == year]
        first = str(year_days[0].date())
        end = str(year_days[-1].date())
        if runs and runs[-1]["mask"] == masks[year]:
            runs[-1]["end"] = end
        else:
            runs.append(dict(first=first, end=end, mask=masks[year], codes=sorted(groups[masks[year]])))
    return runs


def expected_picks(name, runs):
    prior = "original" if name == "original" else "turn7"
    frame = pd.read_csv(ROOT / "v193" / prior / "strict/minutes.csv", keep_default_na=False)
    fields = ["day", "mode", "left", "picks", "positive", "decide", "exposure"]
    ref = frame.loc[frame.day.between(START, CUTOFF), fields].reset_index(drop=True)
    triggers = ((ref["mode"] == "dip") & (ref.left == 11)) | ((ref["mode"] == "jump") & (ref.left == 2))
    assert triggers.sum() == 47
    if name == "original":
        return ref
    table = pd.read_csv(DEST / "plan.csv")
    current = []
    for run in runs:
        span = table[table["first"].between(run["first"], run["end"]) & (table["mask"] == run["mask"])]
        assert len(span) and span.end.le(run["end"]).all()
        current.extend(s for item in span.picks for s in item.split("|"))
    assert len(current) == 47
    ref["picks"] = ""
    value = ""
    sequence = iter(current)
    for i, r in enumerate(ref.itertuples()):
        if triggers.iloc[i]:
            value = next(sequence)
        if r.mode == "cash":
            value = ""
        ref.at[i, "picks"] = value
    return ref


def checkpoint(daily, ticks, pending):
    assert settled(daily)
    assert ticks["mode"] == "cash" and ticks["picks"] == "" and ticks["left"] == 0
    assert ticks["day"] == daily.day and not pending


def execute(name, rule, runs, cache, days, marks, grid, reference):
    first = START
    opening = CAPITAL
    parts = []
    seams = []
    dest = RESULTS / name / rule
    dest.mkdir(parents=True, exist_ok=True)
    for plan in runs:
        assert plan["first"] == first
        m = assemble_pool(name, plan["codes"], cache, days)
        with TemporaryDirectory(dir=dest) as tmp:
            frames = simulate(Path(tmp) / "paper.db", m, rule, first, capital=opening, through=plan["end"])
        daily = frames["daily"]
        last = daily.iloc[-1]
        ticks = frames["minutes"]
        # simulate() seals and reconciles every session against an empty outstanding order list.
        pending = bool(last.waiting) or bool(last.skipped)
        checkpoint(last, ticks.iloc[-1], pending)
        seams.append(dict(name=name, rule=rule, first=first, end=last.day, opening=opening,
                          cash=last.cash, mask=plan["mask"], size=len(plan["codes"])))
        assert last.day == plan["end"]
        first = str(days[days.get_loc(last.day)+1].date())
        opening = last.cash
        parts.append(frames)
        del m
    data = {k: pd.concat([chunk[k] for chunk in parts], ignore_index=True) for k in parts[0]}
    for field, frame in data.items():
        frame.to_csv(dest / (field+".csv"), index=False)
    ticks = data["minutes"]
    pd.testing.assert_frame_equal(ticks[reference.columns], reference, check_exact=True, check_dtype=False)
    goals = pd.DataFrame([s.split() if s else ["cash"]*5 for s in ticks.picks], index=ticks.day)
    assets, ledger = account_window(name, cache, marks, days, grid, dest, goals, CAPITAL)
    daily = data["daily"]
    curve = np.r_[CAPITAL, assets["nav"]]
    np.testing.assert_allclose(ledger.close, daily.nav, atol=1e-6, rtol=0)
    np.testing.assert_allclose(curve[241::241], daily.nav, atol=1e-6, rtol=0)
    assert daily.day.iloc[-1] == CUTOFF and len(daily)*241 == grid.size
    years = (pd.Timestamp(CUTOFF)-pd.Timestamp("2021-12-31")).days / 365.25
    fills = data["fills"]
    peak, trough, _, depth = drawdown(curve)
    def stamp(i):
        return str(pd.Timestamp(grid.ravel()[i-1])) if i else "start"
    period = dict(name=name, rule=rule, cash=opening, annual=(opening/CAPITAL)**(1/years)-1, dd=depth,
                  peak=stamp(peak), trough=stamp(trough), orders=len(data["orders"]), fills=len(fills),
                  turnover=(fills.qty.abs()*fills.price).sum(), cost=fills.fee.sum(), stranded=daily.stranded.sum(),
                  missing=daily.missing.sum(), days=len(daily), max_weight=(assets["largest"]/assets["nav"]).max())
    return period, seams
