# -*- coding: utf-8 -*-
# 离线复核 python Stragety/Impulse/check_priority251.py。先完成V251，见V251.md。
# 独立用交易日滚动窗口和错位一日计算前夜分数，复核全池排名、合并标签、选中数量与失误日期。
import pandas as pd

from capital_core import BASE
from execution_review_core import get
from main_data import ROOT
from selection_core import assemble_pool, market_cache

OUT = ROOT/"v251"
METHODS = ("amount", "clock", "morning")
BATCH = ["pool", "day", "rule", "age", "rest"]


def verify_scores(m, rows):
    cols = m.codes[1:]
    dates = m.days.strftime("%Y-%m-%d")
    assert cols == sorted(cols)
    close = pd.DataFrame(m.close[:, 1:], index=dates, columns=cols).shift(1)
    full = pd.DataFrame(m.amount.iloc[:, 1:].to_numpy(), index=dates, columns=cols)
    historical = pd.DataFrame(m.bars[:, 38:40, 1:, 4].min(axis=1), index=dates, columns=cols)
    today = pd.DataFrame(m.bars[:, 25:30, 1:, 4].transpose(0, 2, 1).reshape(-1, 5)).median(axis=1)
    early = pd.DataFrame(today.to_numpy().reshape(len(dates), -1), index=dates, columns=cols)
    values = {"amount": full.shift(1).rolling(20).median(), "clock": historical.shift(1).rolling(20).median()*close,
              "morning": early*close}
    actual = rows.set_index(["day", "code"]).sort_index()
    previous = pd.Series(dates, index=dates).shift(1)
    assert actual["asof"].tolist() == previous.loc[actual.index.get_level_values("day")].tolist()
    for key, scores in values.items():
        ranks = scores.loc["2022-01-04":"2026-07-28"].rank(axis=1, method="first").astype(int)
        assert ranks.shape == (1105, 105)
        pd.testing.assert_series_equal(ranks.stack(), actual[key], check_names=False, check_exact=True)


def verify_hits(rows, summary):
    for condition in summary.itertuples():
        selected = rows
        for column in ["pool", "period", "rest", "time"]:
            if hasattr(condition, column):
                selected = selected.loc[selected[column] == getattr(condition, column)]
        if condition.scope == "one":
            chosen = selected.sort_values(condition.method).drop_duplicates(BATCH)
        else:
            chosen = selected.loc[selected[condition.method] <= 35]
        assert len(selected) == condition.n and len(chosen) == condition.checks
        assert chosen[condition.label].sum() == condition.hit
        assert set(chosen.index) == set(selected.index[selected[condition.scope+"_"+condition.method]])
        eligible = selected.loc[selected[condition.label]]
        assert len(eligible) == condition.positives and condition.hit+condition.miss == len(eligible)
        by_pair = eligible.groupby(["day", "code"])
        overlap = [len(set(x.index) & set(chosen.index)) for _, x in by_pair]
        assert len(overlap) == condition.distinct and sum(x > 0 for x in overlap) == condition.any_match
        assert sum(x == n for x, n in zip(overlap, by_pair.size(), strict=True)) == condition.all_match


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    audit = OUT/"audit"
    audit.mkdir(exist_ok=True)
    members = pd.read_csv(BASE/"members.csv", dtype=str)[["original", "turn7"]].dropna()
    scores = get(OUT, "ranks")
    assert not scores.duplicated(["pool", "day", "code"]).any() and len(scores) == 232050
    codes = sorted(set(members.original) | set(members.turn7))
    assert len(codes) == 144
    cache, days = market_cache(codes, audit)
    for pool in ("original", "turn7"):
        m = assemble_pool(pool, sorted(members[pool].tolist()), cache, days)
        verify_scores(m, scores.loc[scores.pool == pool])
    rows = get(OUT, "targets")
    keys = BATCH+["code"]
    base = get(ROOT/"v250", "budget")
    use = base[(base.possible > 0) & (base.volume > 0)]
    joined = use.merge(scores, on=["pool", "day", "code"], validate="many_to_one")
    # Empty last limits on excluded zero-lot lines made the full V250 column textual.
    assert joined.last_limit.ne("").all()
    joined["last_limit"] = joined.last_limit.map(float)
    pd.testing.assert_frame_equal(rows.set_index(keys)[joined.set_index(keys).columns].sort_index(),
                                  joined.set_index(keys).sort_index(), check_exact=True)
    assert rows.short.equals(rows.bought < rows.possible)
    assert rows.limited.equals(rows.capacity < rows.possible)
    for filename in ("pools", "periods", "execution"):
        verify_hits(rows, get(OUT, filename))
    flagged = rows.loc[rows.short].copy()
    aggregate = flagged.groupby(["pool", "day", "code"]).agg(
        paths=("code", "size"), limited=("limited", "sum"), amount=("amount", "first"),
        clock=("clock", "first"), morning=("morning", "first"), hit_amount=("one_amount", "sum"),
        hit_clock=("one_clock", "sum"), hit_morning=("one_morning", "sum")).reset_index()
    aggregate.to_csv(OUT/"dates.csv", index=False)
    print("verified", 3*len(scores), "ranks and", len(rows), "assessed stocks")
    print(aggregate.to_string(index=False))
