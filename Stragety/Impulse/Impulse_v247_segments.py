# -*- coding: utf-8 -*-
# 离线核对 python Stragety/Impulse/Impulse_v247_segments.py。先完成V246，详见V247.md。无交易入口。
# 48个连续账户，2024-01-05至2026-07-28，每日十点510300十日跌超4%取高波动五股12日，
# 三日涨超2.5%取滞后动量五股3日。沿用原成交，按共同结清段和股票逐项扣除两档等额差，检查反转。
from itertools import product
from types import SimpleNamespace

import pandas as pd

from balance_attribution_core import by_stock, common_blocks, removal
from block_reset_core import CAPITAL, CUTOFF
from capital_core import BASE
from execution_review_core import get, verify
from main_data import ROOT
from selection_core import assemble_pool, market_cache
from supplement_report_core import equal

SRC = ROOT / "v246"
OUT = ROOT / "v247"
FIRST = "2024-01-05"
KEYS = ["rule", "age", "rest"]
POOLS = ("original", "turn7")
PROVIDERS = ("fixed", *POOLS)


def root(row):
    return SRC / row.pool / row.rule / f"age{row.age}_rest{row.rest}" / row.provider


def reconstruct(accounts):
    members = pd.read_csv(BASE / "members.csv", dtype=str)
    codes = sorted(set(members.turn7.dropna()) | set(members.original.dropna()))
    cache, days = market_cache(codes, OUT)
    m = assemble_pool("union", codes, cache, days)
    paths = list(accounts.itertuples(index=False))
    expected = set(product(("strict", "sell"), (2, 3), (0, 10), POOLS, PROVIDERS))
    assert set(accounts[KEYS+["pool", "provider"]].itertuples(index=False, name=None)) == expected
    assert len(accounts) == len(expected)
    ledgers = [get(root(r), "daily").set_index("day") for r in paths]
    groups = common_blocks(ledgers)
    rows = []
    reference = {}
    for r, daily in zip(paths, ledgers, strict=True):
        folder = root(r)
        log = get(folder, "minutes").set_index("day")
        fills = get(folder, "fills")
        info = SimpleNamespace(**r._asdict(), cost=r.fees, late=fills.minute.gt(fills.start).sum())
        checked, trades, _ = verify(m, info, directory=folder, first=FIRST, sessions=618, capital=r.opening)
        assert daily.equals(checked) and daily.index[-1] == CUTOFF
        equal(r.cash, daily.iloc[-1].cash)
        signals = log[["mode", "left", "picks", "positive", "decide", "exposure"]]
        pd.testing.assert_frame_equal(signals, reference.setdefault(r.pool, signals), check_exact=True)
        stats = by_stock(m, daily, log, trades, groups, r.opening)
        equal(sum(x["fees"] for x in stats), r.fees)
        rows.extend(dict(rule=r.rule, age=r.age, rest=r.rest, provider=r.provider,
                         pool=r.pool, opening=r.opening, **s) for s in stats)
    assert reference["original"][["mode", "left"]].equals(reference["turn7"][["mode", "left"]])
    return pd.DataFrame(rows)


def analyze(data, effects):
    frames = []
    tests = []
    for key, group in data.groupby(KEYS):
        ref = effects.loc[key]
        meta = dict(zip(KEYS, key, strict=True))
        gaps = group.pivot(index=["first", "end", "code"], columns=["pool", "provider"], values="net")
        for pool in POOLS:
            mask = gaps[pool].notna()
            assert mask.eq(mask.fixed, axis=0).all().all()
        gaps = gaps.fillna(0.)
        amounts = group.groupby("provider").opening
        assert amounts.nunique().eq(1).all() and amounts.first().fixed == CAPITAL
        delta = gaps.turn7-gaps.original
        for provider in POOLS:
            cash = amounts.first()[provider]
            equal(cash, ref["cash_"+provider])
            pair = delta[["fixed", provider]].rename(columns={provider: "higher"})
            equal(pair.fixed.sum(), ref.delta_fixed)
            equal(pair.higher.sum(), ref["delta_"+provider])
            for level, fields in (("segment", ["first", "end"]), ("stock", ["code"]),
                                  ("entry", ["first", "end", "code"])):
                table = removal(pair.groupby(level=fields).sum(), cash).reset_index()
                cols = dict(**meta, provider=provider, level=level, opening=cash)
                frames.append(table.assign(**cols))
                biggest = table.loc[table.scaled_change.abs().idxmax()]
                tests.append(dict(**cols, n=len(table), fixed=pair.fixed.sum(), higher=pair.higher.sum(),
                                  reversal=table.reversal.iloc[0], breaks=table.breaks.sum(),
                                  opposite=table.still_opposite.sum(), scaled_change=table.scaled_change.sum(),
                                  top_first=biggest.get("first", ""), top_code=biggest.get("code", ""),
                                  top_change=biggest.scaled_change))
    result = pd.concat(frames, ignore_index=True).fillna("")
    return result, pd.DataFrame(tests)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True, parents=True)
    pnl = reconstruct(get(SRC, "accounts"))
    result, summary = analyze(pnl, get(SRC, "effects").set_index(KEYS))
    pnl.to_csv(OUT/"pnl.csv", index=False)
    result.to_csv(OUT/"removals.csv", index=False)
    summary.to_csv(OUT/"summary.csv", index=False)
    result.loc[result.breaks].to_csv(OUT/"breaks.csv", index=False)
    print(summary.loc[summary.reversal].round(2).to_string(index=False))
    print("segments", pnl["first"].nunique(), "stock codes", pnl.code.nunique(), "entries", len(pnl))
