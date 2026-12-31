# -*- coding: utf-8 -*-
# 仅离线 python Stragety/Impulse/Impulse_v294_prices.py。需V244、V293原资料，详见V294.md。无实盘。
# 原105，510300十点十日跌超4%取高波动五股12日，半仓后确认加仓。三日涨超2.5%取滞后动量五股3日。
# 20日成交额中位至少1亿，3至90元，有量，绝对涨跌低于9.3%。新买单股上限25%，分钟参与1%，
# 纯退出延至60分钟。只改两处十点信号价，四组合分别按严格和允许上涨一价卖出重跑。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import pandas as pd

import paired_replay_core as replay
from annual_path_core import START
from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from intraday_risk_core import account_window, drawdown
from main_data import ROOT, times
from selection_core import assemble_pool, calendar, market_cache

OUT = ROOT / "v294"
HERE = Path(__file__).resolve().parent
EVENTS = {
    "A": ("2025-04-07", "600588", 1346, 1343, "600588 002422 000963 002236 600522",
          "002422 000963 002236 600522 601633"),
    "B": ("2026-03-24", "600703", 1344, 1351, "600487 000960 002008 600522 601857",
          "600487 600703 000960 002008 600522"),
}
CASES = {"base": (), "A": ("A",), "B": ("B",), "AB": ("A", "B")}


def ordered_checks():
    src = pd.read_csv(HERE / "V293_critical.csv", dtype={"code": str, "day": str})
    hit = src.loc[src.in_range.notna()]
    actual = [(pd.Timestamp(row.day).date().isoformat(), row.code, row.cents, row.in_range)
              for row in hit.itertuples()]
    assert actual == [e[:4] for e in EVENTS.values()]
    assert hit.side.eq("dip").all()


def signal_only(reader, labels, seen):
    changes = {EVENTS[key][0]: EVENTS[key] for key in labels}

    def wrapped(market, i):
        result = reader(market, i)
        day = market.days[i].date().isoformat()
        if day in changes:
            event = changes[day]
            j = list(market.codes).index(event[1])
            assert day not in seen
            for field in ("minute", "five"):
                series = result[field]
                assert series["codes"][j] == event[1] and series["volume"][j] > 0
                assert abs(series["close"][j]*100 - event[2]) < 1e-7
                series["close"][j] = event[3]/100
            seen.append(day)
        return result

    return wrapped


def verify_targets(log, reference, labels):
    fields = ["day", "mode", "left", "positive", "decide", "exposure"]
    pd.testing.assert_frame_equal(log[fields], reference[fields], check_exact=True, check_dtype=False)
    expected = reference.picks.copy()
    for key in labels:
        event = EVENTS[key]
        first = reference.index[reference.day.eq(event[0])].item()
        assert list(reference.left.iloc[first:first+12]) == list(range(11, -1, -1))
        assert expected.iloc[first:first+12].eq(event[4]).all()
        expected.iloc[first:first+12] = event[5]
    assert log.picks.equals(expected)
    return int(log.picks.ne(reference.picks).sum())


def run(rule):
    root = OUT / rule
    root.mkdir(parents=True, exist_ok=True)
    members = pd.read_csv(BASE / "members.csv", dtype=str).original.dropna().tolist()
    assert len(members) == 105 and set(members) == set(pd.read_csv(HERE/"original105.csv", dtype=str).code)
    marks = {}
    bundle = market_cache(members, root, marks)
    cache = bundle[0]
    days = bundle[1]
    assert set(cache) == set(marks) == set(members) | {"510300"}
    assert len(days) == 1437 and days[0] == pd.Timestamp("2020-09-01") and days[-1] == pd.Timestamp("2026-08-06")
    market = assemble_pool("original", members, cache, days)
    dates = calendar()
    grid = times(dates).to_numpy().reshape(-1, 241)[(dates >= START) & (dates <= CUTOFF)]
    ref = ROOT / "v244" / "original" / rule / "age2_rest10"
    reference = pd.read_csv(ref / "minutes.csv", keep_default_na=False)
    assert len(reference) == len(grid) == 1105
    print(rule, "validated market", flush=True)
    paths = []
    for case, labels in CASES.items():
        folder = root / case
        folder.mkdir(exist_ok=True)
        seen = []
        hook = signal_only(replay.quotes_at, labels, seen)
        with TemporaryDirectory(dir=folder) as temp, patch.object(replay, "quotes_at", hook):
            data = replay.simulate(Path(temp) / "paper.db", market, rule, START, capital=CAPITAL,
                                   through=CUTOFF, quote_age=2, rest_minutes=10)
        assert seen == [EVENTS[key][0] for key in labels]
        for key, frame in data.items():
            path = folder / (key+".csv")
            frame.to_csv(path, index=False)
            if case == "base":
                assert path.read_bytes() == (ref/path.name).read_bytes(), path
        log = data["minutes"]
        changed = verify_targets(log, reference, labels)
        assert changed == len(labels)*12
        daily = data["daily"].set_index("day")
        assert settled(daily.iloc[-1]) and daily.index[0] == START and daily.index[-1] == CUTOFF
        goals = pd.DataFrame([p.split() if p else ["cash"]*5 for p in log.picks], index=log.day)
        result = account_window("original", cache, marks, days, grid, folder, goals, CAPITAL)
        nav = np.r_[CAPITAL, result[0]["nav"]]
        np.testing.assert_allclose(nav[241::241], daily.nav, atol=1e-6, rtol=0)
        np.testing.assert_allclose(result[1].close, daily.nav, atol=1e-6, rtol=0)
        risk = drawdown(nav)
        trades = data["fills"]
        assert (trades.minute-trades.start).between(0, 10).all()
        final = daily.cash.iloc[-1]
        years = (pd.Timestamp(CUTOFF)-pd.Timestamp("2021-12-31")).days/365.25
        paths.append(dict(rule=rule, case=case, changed_days=changed, cash=final,
                          annual=(final/CAPITAL)**(1/years)-1, drawdown=risk[3],
                          trough=str(pd.Timestamp(grid.ravel()[risk[1]-1])), orders=len(data["orders"]),
                          fills=len(trades), fee=trades.fee.sum(), missing=daily.missing.sum(),
                          stranded=daily.stranded.sum()))
        print(rule, case, "verified and settled", final, flush=True)
    return paths


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    ordered_checks()
    with ProcessPoolExecutor(max_workers=2) as workers:
        rows = [row for group in workers.map(run, ("strict", "sell")) for row in group]
    paths = pd.DataFrame(rows)
    assert len(paths) == 8 and not paths.duplicated(["rule", "case"]).any()
    paths.to_csv(OUT/"paths.csv", index=False)
    print(paths.to_string(index=False))
