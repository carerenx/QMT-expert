# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/check_annual241.py。先运行V241，见V241.md。
# 以年初可用的结清日期重建分数和前二，逐段核账，独立计数全部年度两股组合，不含实盘。
from collections import Counter
from itertools import combinations

import numpy as np
import pandas as pd

from annual_additions_core import OUTPUT, YEARS, METHODS, boundaries
from subset_effect_core import DEST
from supplement_core import RULES
from supplement_report_core import equal


def counts(choices):
    freq = Counter({0: 1})
    for annual in choices:
        next_freq = Counter()
        for start, n in freq.items():
            for amount in annual:
                next_freq[start+amount] += n
        freq = next_freq
    return freq


def check_scores(dates, codes, table):
    # Sum each background size separately from the fee-paid account differences.
    for year in YEARS:
        before = dates[dates.end < f"{year}-01-01"].index
        table_y = table[table.year == year].set_index("code")
        assert table_y.training.eq(len(before)).all() and table_y.last_end.eq(dates.loc[before].end.max()).all()
        raw = pd.read_csv(OUTPUT / "strict.csv", index_col=0).loc[before].sum()
        raw.index = raw.index.astype(int)
        for i, c in enumerate(codes):
            levels = []
            for k in range(7):
                gains = [raw[m | (1 << i)]-raw[m] for m in range(128) if m.bit_count() == k and not m & (1 << i)]
                levels.append(sum(gains)/len(gains))
            assert abs(sum(levels)/7-table_y.at[c, "prior_net"]) <= .0050001
        for rank, by in (("history_rank", "prior_net"), ("annual_rank", "amount")):
            sorted_table = table_y.sort_values([by, "turnover_2020_rank"], ascending=[False, True])
            assert sorted_table[rank].tolist() == list(range(1, 8))
    assert table.groupby("year").unfinished.first().to_dict() == {y: int(y == 2024) for y in YEARS}


def units(x):
    value = int(round(float(x)*1e6))
    assert abs(value/1e6-x) < 1e-7
    return value


def verify(rule, dates, scores, codes):
    targets = pd.read_csv(DEST / "plan.csv")
    reps = targets.set_index(["first", "mask"]).rep.to_dict()
    cases = pd.read_csv(DEST / "cases.csv", float_precision="round_trip")
    source = cases[cases.rule == rule].set_index(["first", "rep"])
    cash = source.cash.map(units).to_dict()
    available = dates[dates.index >= "2022-01-01"]
    assert len(available) == 41 and available.events.sum() == 47
    paths = {}
    metadata = []
    options = list(combinations(range(7), 2))
    for pair in options + [tuple(range(7))]:
        mask = sum(2**n for n in pair)
        paths[mask] = {day: cash[day, reps[day, mask]]-cash[day, reps[day, 0]] for day in available.index}
    yearly = pd.read_csv(OUTPUT / "years.csv")
    yearly = yearly[yearly.rule == rule].set_index(["method", "year"])
    summary = pd.read_csv(OUTPUT / "summary.csv")
    summary = summary[summary.rule == rule].set_index("method")
    aggregated = []
    for y in YEARS:
        aggregated.append([sum(n for d, n in v.items() if d.startswith(str(y))) for k, v in paths.items() if k != 127])
    dist = counts(aggregated)
    assert sum(dist.values()) == 21**5
    for method in METHODS:
        gains = []
        for year in YEARS:
            entry = yearly.loc[method, year]
            current = scores[scores.year == year]
            if method == "known":
                names = {"002400", "002466"}
            elif method == "turn7":
                names = set(codes)
            else:
                col = dict(annual="annual_rank", history="history_rank", frozen="turnover_2020_rank")[method]
                names = set(current[current[col] <= 2].code)
            assert names == set(entry.picks.split())
            mask = sum(2**codes.index(c) for c in names)
            assert mask == entry["mask"]
            block = []
            for d, v in paths[mask].items():
                if not d.startswith(str(year)):
                    continue
                block.append(v)
                case = source.loc[(d, reps[d, mask])]
                base = source.loc[(d, reps[d, 0])]
                metadata.append(dict(rule=rule, method=method, first=d, end=case.end, picks=entry.picks,
                                     events=case.events, delta=v/1e6, fees=case.cost-base.cost,
                                     turnover=case.amount-base.amount, missing=case.missing-base.missing))
            equal(sum(block)/1e6, entry.net)
            gains.extend(block)
        net = sum(gains)
        total = summary.loc[method]
        equal(net/1e6, total.net)
        equal(sum(sorted(gains)[:-3])/1e6, total.without_three)
        assert total.lower == sum(n for k, n in dist.items() if k < net-1)
        assert total.ties == sum(n for k, n in dist.items() if abs(k-net) <= 1)
    return metadata


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    dates = boundaries()
    scores = pd.read_csv(OUTPUT / "scores.csv", dtype={"code": str})
    codes = sorted(set(scores.code))
    check_scores(dates, codes, scores)
    frame = pd.DataFrame([item for rule in RULES for item in verify(rule, dates, scores, codes)])
    frame.to_csv(OUTPUT / "blocks.csv", index=False)
    print(frame.groupby(["rule", "method"])[["delta", "fees", "turnover", "missing"]].sum().round(2))
