"""V241. Annual choices made only from completed independent episodes."""
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

import numpy as np
import pandas as pd

from block_reset_core import CUTOFF, base_for
from main_data import ROOT
from subset_effect_core import DEST
from supplement_core import FOCUS
from supplement_report_core import equal

OUTPUT = ROOT / "v241"
YEARS = tuple(range(2022, 2027))
PAIR_MASKS = tuple(sum(1 << i for i in pair) for pair in combinations(range(7), 2))
METHODS = ("history", "annual", "frozen", "known", "turn7")


def in_cents(value):
    return int((Decimal(str(value))*100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def ordered(scores, priority):
    assert set(scores) == set(priority) and len(scores) == len(priority)
    assert all(np.isfinite(float(s)) for s in scores.values())
    return sorted(priority, key=lambda c: (-scores[c], priority.index(c), c))


def choose(year, balances, contributions, turnover, priority):
    cutoff = f"{year}-01-01"
    assert balances.index.is_unique and balances.index.is_monotonic_increasing
    settled = balances[balances.end < cutoff]
    assert len(settled) and (settled.index <= settled.end).all()
    section = contributions.loc[settled.index]
    assert section.index.equals(settled.index) and not section.isna().any().any()
    assert len(section.columns) == 7 and set(section.columns) == set(priority)
    score = section.sum().map(in_cents).to_dict()
    amounts = turnover[turnover.index.year == year-1]
    assert len(amounts) and amounts.index.is_unique and not amounts.isna().any().any()
    assert amounts.index.min().month == 1 and amounts.index.max().month == 12
    total = amounts.sum().to_dict()
    assert min(total.values()) > 0
    history = ordered(score, priority)
    annual = ordered(total, priority)
    result = []
    for c in priority:
        result.append(dict(year=year, code=c, turnover_2020_rank=priority.index(c)+1,
                           training=len(settled), last_end=settled.end.max(),
                           unfinished=int(((balances.index < cutoff) & (balances.end >= cutoff)).sum()),
                           last_session=str(amounts.index.max().date()), sessions=len(amounts),
                           prior_net=score[c]/100, history_rank=history.index(c)+1,
                           amount=total[c], annual_rank=annual.index(c)+1))
    return result


def encode(group, codes):
    assert set(group) <= set(codes) and len(group) == len(set(group))
    return sum(1 << codes.index(c) for c in group)


def label(mask, codes):
    return " ".join(c for i, c in enumerate(codes) if mask & (1 << i))


def freeze(table, codes):
    selection = {}
    assert sorted(table.year.unique()) == list(YEARS)
    for year, group in table.groupby("year"):
        assert set(group.code) == set(codes) and len(group) == 7
        assert group.last_end.lt(f"{year}-01-01").all() and group.last_session.lt(f"{year}-01-01").all()
        selected = {}
        for name, rank in (("history", "history_rank"), ("annual", "annual_rank"), ("frozen", "turnover_2020_rank")):
            assert sorted(group[rank]) == list(range(1, 8))
            selected[name] = encode(group.loc[group[rank] <= 2, "code"].tolist(), codes)
        selected["known"] = encode(FOCUS, codes)
        assert set(selected.values()) <= set(PAIR_MASKS)
        selected["turn7"] = 127
        selection[year] = selected
    return selection


def boundaries():
    records = base_for("turn7", "strict")[1].set_index("first")
    calendar = pd.read_csv(ROOT / "v198/calendar.csv", index_col="day").flat
    ends = calendar[calendar & ~calendar.shift(fill_value=True)].index
    assert len(records) == 52 and records.end.tolist() == ends.tolist() and ends[-1] == CUTOFF
    return records[["end", "events"]]


def payoffs(rule, plan, data, dates):
    choices = plan.merge(data[data.rule == rule], on=["first", "end", "rep"], how="left", validate="many_to_one")
    assert len(choices) == 128 * 52 and not choices.pnl.isna().any() and choices.flat.all()
    assert (choices.cash == choices.equity).all() and (choices.due == 0).all()
    assert choices.end.eq(choices["first"].map(dates.end)).all()
    matrix = choices.pivot(index="first", columns="mask", values="pnl").sort_index(axis=1)
    assert matrix.index.equals(dates.index) and matrix.columns.tolist() == list(range(128))
    assert np.isfinite(matrix.to_numpy()).all()
    return matrix.sub(matrix[0], axis=0)


def exhaustive(values):
    """Enumerate every annual combination including ties. Count equal paths separately."""
    result = np.array([0.])
    for row in values:
        assert len(row) and np.isfinite(row).all()
        result = np.add.outer(result, row).ravel()
    return result


def assess(rule, matrix, dates, selection, codes):
    year = matrix.index.str[:4].astype(int)
    delta = matrix[year.isin(YEARS)]
    annual = delta.groupby(delta.index.str[:4].astype(int)).sum()
    assert list(annual.index) == list(YEARS)
    annual_pairs = annual[list(PAIR_MASKS)]
    distribution = exhaustive(annual_pairs.to_numpy())
    assert len(distribution) == 21**5
    fixed = annual_pairs.sum().to_numpy()
    equal(distribution.mean(), fixed.mean())
    records = []
    detail = []
    for method in METHODS:
        seq = []
        for y in YEARS:
            mask = selection[y][method]
            subset = delta.loc[delta.index.str.startswith(str(y)), mask]
            seq.append(subset)
            reference = annual_pairs.loc[y].to_numpy()
            records.append(dict(rule=rule, year=y, method=method, mask=mask, picks=label(mask, codes),
                                blocks=len(subset), events=dates.loc[subset.index].events.sum(), net=subset.sum(),
                                wins=int((subset > 1e-6).sum()), losses=int((subset < -1e-6).sum()),
                                vs_full=subset.sum()-annual.at[y, 127], above_pairs=int((reference < subset.sum()-1e-6).sum())))
        path = pd.concat(seq)
        assert path.index.equals(delta.index)
        net = path.sum()
        without = path.drop(path.nlargest(3).index).sum()
        year_sums = path.groupby(path.index.str[:4]).sum()
        lower = int((distribution < net-1e-6).sum())
        ties = int((abs(distribution-net) <= 1e-6).sum())
        above = net - annual[selection[YEARS[0]]["frozen"]].sum()
        detail.append(dict(rule=rule, method=method, net=net, vs_frozen=above,
                           vs_full=net-annual[127].sum(), positive_years=(year_sums > 1e-6).sum(),
                           best_year=year_sums.idxmax(), without_year=net-year_sums.max(),
                           best=path.idxmax(), peak=path.max(), without_three=without,
                           fixed_below=int((fixed < net-1e-6).sum()), fixed_ties=int((abs(fixed-net) <= 1e-6).sum()),
                           lower=lower, ties=ties, total=len(distribution), fraction=lower/len(distribution),
                           passes=(above > 1e-6 and without > 1e-6 and lower/len(distribution) >= .95)
                           if method == "history" else None))
    return pd.DataFrame(records), pd.DataFrame(detail)
