"""V239. Frozen subset tests for the seven V144 additions, without replacements."""
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pandas as pd

from block_names_core import account
from block_reset_core import CAPITAL, CUTOFF, SPLIT, base_for, measure
from capital_core import BASE
from main_data import ROOT
from paired_replay_core import simulate
from selection_core import features_2020, score_2020

OUT = ROOT / "v239"
FIRST = "2021-01-06"
FOCUS = frozenset(("002400", "002466"))
MAIN = ("core98", "pair", "rest", "turn7")
RULES = ("strict", "sell")


def candidates():
    data = features_2020()
    core = score_2020(data).index[:98].tolist()
    outsiders = data[~data.index300].sort_index().sort_values("turnover", ascending=False, kind="stable")
    seven = outsiders.index[:7].tolist()
    saved = pd.read_csv(Path(__file__).with_name("V210_pools.csv"), dtype=str)
    assert core + seven == saved.turn7.tolist()
    assert sorted(core + seven) == pd.read_csv(BASE / "members.csv", dtype=str).turn7.dropna().tolist()
    return subsets(core, seven)


def subsets(core, seven):
    assert len(core) == 98 and len(seven) == 7 and len(set(core + seven)) == 105
    assert FOCUS < set(seven)
    groups = {"core98": sorted(core), "pair": sorted(core + list(FOCUS)), "turn7": sorted(core + seven)}
    for a, b in combinations(sorted(seven), 2):
        label = "rest" if {a, b} == FOCUS else "omit_" + a + "_" + b
        groups[label] = sorted(set(core + seven) - {a, b})
    assert len(groups) == 24
    return groups


def reference(rule, first, frames):
    base = ROOT / "v193" / "turn7" / rule
    if first is not None:
        base = ROOT / "v234" / "turn7" / rule / first
    for label, actual in frames.items():
        prior = pd.read_csv(base / (label + ".csv"), dtype={"code": str},
                            keep_default_na=False, float_precision="round_trip")
        field = "date" if "date" in prior else "day"
        if field == "date":
            actual = actual.assign(date=actual.date.dt.strftime("%Y-%m-%d"))
        pd.testing.assert_frame_equal(actual, prior[prior[field] <= CUTOFF], check_exact=True, check_dtype=False)


def replay(inputs, rule, block, expected, output=OUT):
    m = inputs.market
    continuous = block is None
    first = FIRST if continuous else block.first
    end = CUTOFF if continuous else block.end
    label = "continuous" if continuous else first
    dest = output / m.pool / rule / label
    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest) as tmp:
        frames = simulate(Path(tmp) / "day.db", m, rule, first, capital=CAPITAL, through=end)
    log = frames["minutes"]
    if m.pool == "turn7":
        reference(rule, None if continuous else first, frames)
    fields = ["day", "mode", "left", "positive", "decide", "exposure"]
    sample = expected[expected.day.between(first, end)].reset_index(drop=True)
    pd.testing.assert_frame_equal(log[fields], sample[fields], check_exact=True, check_dtype=False)
    fresh = log[((log["mode"] == "dip") & (log.left == 11)) |
                ((log["mode"] == "jump") & (log.left == 2))]
    assert len(fresh) == (59 if continuous else block.events)
    if not continuous:
        assert fresh.day.tolist() == block.names.split() and len(log) == block.days
    result = measure(inputs, dest, frames)
    trades = frames["fills"]
    amount = (trades.qty.abs() * trades.price).sum()
    stage = "full" if continuous else ("early" if end <= SPLIT else "recent")
    row = dict(pool=m.pool, size=len(m.codes)-1, rule=rule, label=label, first=first, end=end, stage=stage,
               events=len(fresh), days=len(log), amount=amount, **result)
    if not row["flat"]:
        pd.DataFrame([row]).to_csv(dest / "unsettled.csv", index=False)
        raise ValueError(f"unsettled at {dest}")
    days = m.days.strftime("%Y-%m-%d").tolist()
    by_code = account(m, dest, SimpleNamespace(**row), days)
    pd.DataFrame.from_dict(by_code, orient="index").rename_axis("code").to_csv(dest / "by_code.csv")
    return row


def run_pool(inputs):
    rows = []
    name = inputs.market.pool
    for rule in RULES:
        base, blocks = base_for("turn7", rule)
        expected = base["minutes"]
        for block in blocks.itertuples():
            rows.append(replay(inputs, rule, block, expected))
        print(name, rule, "52 blocks", flush=True)
        if name in MAIN:
            rows.append(replay(inputs, rule, None, expected))
            print(name, rule, "continuous", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / name / "summary.csv", index=False)
    return df
