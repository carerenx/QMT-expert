# -*- coding: utf-8 -*-
# 离线模拟 python Stragety/Impulse/Impulse_v248_lot.py。先跑V246，详见V248.md。无交易入口。
# 仅重放补七2026-06-09至07-28，十点510300十日跌超4%高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 急跌半仓确认后追加，单股新买上限25%，分钟参与1%。只限制600176在首次成交日或6月9至25日累计
# 模拟买入，余单0根时200股、10根时100股。原委托、目标和卖出不变，对照不限量。
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from block_reset_core import CUTOFF, settled
from buy_cap_core import CLEAR, CODE, FIRST, MODES, PurchaseCap
from capital_core import BASE
from execution_review_core import get
from exit_cap_core import arrays, grid_for
from intraday_risk_core import drawdown
from main_data import ROOT
from paired_replay_core import simulate
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal

SRC = ROOT / "v246"
OUT = ROOT / "v248"
PRIOR = "2026-06-08"


def run(m, cache, marks, grid, row, mode):
    branch = Path("turn7") / row.rule / f"age{row.age}_rest{row.rest}" / row.provider
    src = SRC / branch
    dest = OUT / branch / mode
    dest.mkdir(exist_ok=True, parents=True)
    previous = get(src, "daily").set_index("day")
    assert settled(previous.loc[PRIOR]) and not previous.at[PRIOR, "waiting"]
    assert previous.index[previous.index.get_loc(PRIOR)+1] == FIRST
    opening = float(previous.at[PRIOR, "cash"])
    limit = PurchaseCap(mode, row.rest)
    with TemporaryDirectory(dir=dest) as tmp:
        data = simulate(Path(tmp)/"local.db", m, row.rule, FIRST, capital=opening, through=CUTOFF,
                        quote_age=row.age, rest_minutes=row.rest, router_factory=limit)
    for key, frame in data.items():
        frame.to_csv(dest/(key+".csv"), index=False)
        old = get(src, key)
        stamp = "day" if "day" in old else "date"
        before = old.loc[old[stamp] >= FIRST].reset_index(drop=True)
        current = get(dest, key)
        if key == "minutes" and row.provider == "fixed":
            # V245 logged two days of waiting at its January 2024 launch, long since expired.
            assert before.initial.eq(2).all() and before.standby.eq(0).all()
            before = before.drop(columns=["initial", "standby"])
        if mode == "control" or row.provider == "fixed":
            pd.testing.assert_frame_equal(current, before, check_dtype=False, check_exact=True)
        elif key == "minutes":
            fields = ["day", "mode", "picks", "left", "positive", "decide", "exposure"]
            pd.testing.assert_frame_equal(current[fields], before[fields], check_exact=True)
    daily = data["daily"].set_index("day")
    assert settled(daily.loc[CLEAR]) and settled(daily.loc[CUTOFF])
    nav = arrays(m, cache, marks, grid, dest, data["minutes"], opening)
    np.testing.assert_allclose(nav[240::241], daily.nav, rtol=0, atol=1e-6)
    fills = get(dest, "fills")
    focus = fills[(fills.code == CODE) & (fills.date <= CLEAR)]
    assert len(focus) and focus.qty.sum() == 0
    buys = focus.loc[focus.qty > 0]
    diff = daily.at[CUTOFF, "cash"]-row.cash
    if mode == "control":
        equal(diff, 0)
    return dict(rule=row.rule, age=row.age, rest=row.rest, provider=row.provider, mode=mode,
                initial=row.opening, opening=opening, used=limit.used,
                bought=buys.qty.sum(), first=buys.date.min(), last=buys.date.max(),
                net=-(focus.price*focus.qty+focus.fee).sum(), clear=daily.at[CLEAR, "cash"],
                cash=daily.at[CUTOFF, "cash"], change=diff, dd_tail=drawdown(np.r_[opening, nav])[3],
                orders=len(data["orders"]), fills=len(fills), fees=fills.fee.sum(),
                missing=daily.missing.sum(), stranded=daily.stranded.sum())


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    members = pd.read_csv(BASE/"members.csv", dtype=str)
    codes = members.turn7.dropna().tolist()
    assert len(set(codes)) == len(codes) == 105 and CODE in codes and CODE not in set(members.original)
    prices = {}
    raw, days = market_cache(codes, OUT, prices)
    assert set(raw) == set(prices) == set(codes) | {"510300"}
    market = assemble_pool("turn7", codes, raw, days)
    clock = grid_for(FIRST, CUTOFF)
    before = get(SRC, "accounts").query("pool=='turn7'")
    assert len(before) == 24 and not before.duplicated(["rule", "age", "rest", "provider"]).any()
    output = []
    for scenario in MODES:
        for r in before.itertuples():
            output.append(run(market, raw, prices, clock, r, scenario))
        print(scenario, "done", flush=True)
    result = pd.DataFrame(output)
    result.to_csv(OUT/"cases.csv", index=False)
    print(result.groupby(["mode", "rest", "provider"]).change.agg(["min", "max"]).round(2))
