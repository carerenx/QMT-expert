# -*- coding: utf-8 -*-
# 离线回放 python Stragety/Impulse/Impulse_v246_cross.py。依赖V244、V245，见V246.md，无交易入口。
# 1月4日已结清后两池用彼此及自身余额，2024-01-05至2026-07-28。十点510300十日跌超4%高波动五股12日，
# 三日涨超2.5%滞后动量五股3日。3至90元、有量、绝对涨跌低于9.3%、近20日成交额中位至少1亿。
# 急跌先半仓确认后追加，25%单股新买、1%分钟参与，两档取价、余单和一价卖出条件均沿用V244。
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from block_reset_core import CAPITAL, CUTOFF, settled
from capital_core import BASE
from execution_review_core import folder, get
from intraday_risk_core import account_window, drawdown
from main_data import ROOT, times
from paired_replay_core import simulate
from selection_core import assemble_pool, calendar, market_cache

OUT = ROOT / "v246"
BOTH = ("original", "turn7")
FLAT = "2024-01-04"
START = "2024-01-05"


def segment(src, key):
    ref = get(src, key)
    field = "day" if "day" in ref else "date"
    return ref.loc[ref[field] >= START].reset_index(drop=True)


def run(job):
    pool, rule = job
    dest = OUT / pool / rule
    dest.mkdir(exist_ok=True, parents=True)
    members = pd.read_csv(BASE / "members.csv", dtype=str)[pool].dropna().tolist()
    marks = {}
    cache, days = market_cache(members, dest, marks)
    assert len(days) == 1437 and set(marks) == set(cache) == set(members) | {"510300"}
    m = assemble_pool(pool, members, cache, days)
    dates = calendar()
    assert dates.get_loc(FLAT)+1 == dates.get_loc(START)
    grid = times(dates).to_numpy().reshape(-1, 241)[(dates >= START) & (dates <= CUTOFF)]
    rows = []
    for age, rest in product((2, 3), (10, 0)):
        source = folder(pool, rule, age, rest)
        log = segment(source, "minutes")
        original = get(source, "daily").set_index("day")
        assert settled(original.loc[FLAT])
        previous = original.at["2023-12-29", "nav"]
        prior_cash = original.at[FLAT, "cash"]
        inherited = original.at[CUTOFF, "cash"]/previous-1
        fresh = ROOT / "v245" / pool / rule / source.name / "2024"
        before = get(fresh, "daily").set_index("day").loc[:FLAT]
        assert len(before) == 3 and before.cash.eq(CAPITAL).all() and all(settled(x) for x in before.itertuples())
        assert get(fresh, "orders").date.min() == "2024-01-15"
        fields = ["day", "mode", "left", "picks", "positive", "decide", "exposure"]
        for provider in (pool, next(name for name in BOTH if name != pool), "fixed"):
            opening = CAPITAL
            if provider == "fixed":
                root = fresh
                ticks = segment(root, "minutes")
                daily = segment(root, "daily").set_index("day")
                orders = segment(root, "orders")
                trades = segment(root, "fills")
                src = root
                root = dest / source.name / provider
                root.mkdir(exist_ok=True, parents=True)
                for key in ("minutes", "daily", "orders", "fills"):
                    segment(src, key).to_csv(root / (key+".csv"), index=False)
            else:
                peer = get(folder(provider, rule, age, rest), "daily").set_index("day")
                assert settled(peer.loc[FLAT])
                opening = float(peer.at[FLAT, "cash"])
                root = dest / source.name / provider
                root.mkdir(exist_ok=True, parents=True)
                with TemporaryDirectory(dir=root) as tmp:
                    data = simulate(Path(tmp)/"day.db", m, rule, START, capital=opening, through=CUTOFF,
                                    quote_age=age, rest_minutes=rest)
                for key, frame in data.items():
                    frame.to_csv(root / (key+".csv"), index=False)
                    if provider == pool:
                        pd.testing.assert_frame_equal(get(root, key), segment(source, key),
                                                      check_exact=True, check_dtype=False)
                ticks = data["minutes"]
                daily = data["daily"].set_index("day")
                orders = data["orders"]
                trades = data["fills"]
            pd.testing.assert_frame_equal(ticks[fields], log[fields], check_exact=True, check_dtype=False)
            assert len(daily) == len(grid) and settled(daily.iloc[-1])
            plans = pd.DataFrame([s.split() if s else ["cash"]*5 for s in ticks.picks], index=ticks.day)
            assets, checks = account_window(pool, cache, marks, days, grid, root, plans, opening)
            nav = np.r_[opening, assets["nav"]]
            np.testing.assert_allclose(nav[241::241], daily.nav, atol=1e-6, rtol=0)
            np.testing.assert_allclose(checks.close, daily.nav, atol=1e-6, rtol=0)
            rows.append(dict(pool=pool, rule=rule, age=age, rest=rest, provider=provider, opening=opening,
                             previous=previous, prior_cash=prior_cash, inherited=inherited,
                             cash=nav[-1], gain=nav[-1]/opening-1, dd=drawdown(nav)[3],
                             orders=len(orders), fills=len(trades), fees=trades.fee.sum(),
                             amount=(trades.qty.abs()*trades.price).sum(), missing=daily.missing.sum(),
                             stranded=daily.stranded.sum()))
        print(pool, rule, age, rest, "matched three balances", flush=True)
    return rows


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=4) as workers:
        rows = [row for batch in workers.map(run, product(BOTH, ("strict", "sell"))) for row in batch]
    result = pd.DataFrame(rows)
    assert len(result) == 48 and not result.duplicated(["pool", "rule", "age", "rest", "provider"]).any()
    result.to_csv(OUT / "accounts.csv", index=False)
    print(result.groupby(["pool", "provider"]).gain.agg(["min", "max"]))
