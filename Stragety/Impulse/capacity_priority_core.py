"""Rank each entire pool before using the simulated target or budget. See V251.md."""
import numpy as np
import pandas as pd

METHODS = ("amount", "clock", "morning")
GROUPS = ["pool", "rule", "age", "rest", "day"]
FIRST = "2022-01-04"
LAST = "2026-07-28"


def ordinal(codes, scores):
    assert len(set(codes)) == len(codes) == len(scores)
    assert np.isfinite(scores).all() and np.min(scores) >= 0
    order = np.lexsort((codes, scores))
    ranks = np.empty(len(scores), dtype=int)
    ranks[order] = np.arange(1, len(scores)+1)
    return ranks


def prior(codes, close, amounts, times):
    assert amounts.shape == times.shape == (20, len(codes))
    assert np.isfinite(close).all() and (close > 0).all()
    assert np.isfinite(amounts).all() and (amounts >= 0).all()
    assert np.isfinite(times).all() and (times >= 0).all()
    return dict(amount=ordinal(codes, np.median(amounts, axis=0)),
                clock=ordinal(codes, np.median(times, axis=0)*close))


def early(codes, close, volumes):
    assert volumes.shape == (5, len(codes))
    assert np.isfinite(close).all() and (close > 0).all()
    assert np.isfinite(volumes).all() and (volumes >= 0).all()
    return ordinal(codes, np.median(volumes, axis=0)*close)


def scores(m, i):
    assert i >= 20 and m.codes[0] == "510300"
    codes = m.codes[1:]
    close = m.close[i-1, 1:]
    window = slice(i-20, i)
    at_open = m.bars[window, 38:40, 1:, 4].min(axis=1)
    amounts = m.amount.iloc[window, 1:].to_numpy()
    previous = prior(codes, close, amounts, at_open)
    return dict(**previous, morning=early(codes, close, m.bars[i, 25:30, 1:, 4]))


def ranks(m):
    dates = m.days.strftime("%Y-%m-%d")
    start = m.days.get_loc(FIRST)
    end = m.days.get_loc(LAST)+1
    codes = m.codes[1:]
    assert len(codes) == 105 and end-start == 1105
    results = [scores(m, i) for i in range(start, end)]
    frame = pd.DataFrame({k: np.concatenate([r[k] for r in results]) for k in METHODS})
    frame["pool"] = m.pool
    frame["day"] = np.repeat(dates[start:end], len(codes))
    frame["asof"] = np.repeat(dates[start-1:end-1], len(codes))
    frame["code"] = np.tile(codes, end-start)
    assert frame["asof"].lt(frame.day).all()
    return frame


def align(ranking, targets):
    eligible = targets.loc[targets.possible.ge(100) & targets.volume.gt(0)].copy()
    assert not eligible.duplicated(GROUPS+["code"]).any()
    result = eligible.merge(ranking, how="left", on=["pool", "day", "code"], validate="many_to_one")
    assert result[list(METHODS)].notna().all().all()
    grouped = result.groupby(GROUPS)
    assert grouped.size().between(1,5).all()
    for method in METHODS:
        result["one_"+method] = grouped[method].transform("min").eq(result[method])
        result["list_"+method] = result[method].le(35)
        assert result.groupby(GROUPS)["one_"+method].sum().eq(1).all()
    result["period"] = np.where(result.day < "2024-01-01", "early", "recent")
    return result


def summarize(frame, fields):
    rows = []
    for key, chunk in frame.groupby(fields):
        meta = dict(zip(fields, key, strict=True))
        for label in ("short", "limited"):
            affected = chunk.loc[chunk[label]]
            pairs = affected.groupby(["day", "code"])
            for scope in ("one", "list"):
                for method in METHODS:
                    flag = scope+"_"+method
                    hit = int(affected[flag].sum())
                    checks = int(chunk[flag].sum())
                    rows.append(dict(**meta, label=label, scope=scope, method=method, n=len(chunk),
                                     checks=checks, positives=len(affected), hit=hit, miss=len(affected)-hit,
                                     other=checks-hit, affected_days=affected.day.nunique(),
                                     affected_batches=affected.groupby(GROUPS).ngroups,
                                     distinct=pairs.ngroups, any_match=int(pairs[flag].any().sum()),
                                     all_match=int(pairs[flag].all().sum())))
    return pd.DataFrame(rows)
