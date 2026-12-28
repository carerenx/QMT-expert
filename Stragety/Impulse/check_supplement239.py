# 离线核验 python Stragety/Impulse/check_supplement239.py。先回放V239，不接入交易系统，见V239.md。
# 对逐段名单、独立撮合、连续账户及冻结对照复算差额，任何未清段均不进入净额比较。
from itertools import combinations

import pandas as pd

from block_reset_core import CUTOFF
from main_data import ROOT
from supplement_core import FOCUS, MAIN, OUT, RULES
from supplement_report_core import account_check, aligned, continuous, contrast, deltas, equal


def read(path, **kwargs):
    return pd.read_csv(path, float_precision="round_trip", **kwargs)


def members():
    names = pd.read_csv(OUT / "members.csv", dtype=str)
    groups = {label: set(names[label].dropna()) for label in names}
    base = set(pd.read_csv(ROOT / "v157/members.csv", dtype=str).combined.dropna())
    full = groups["turn7"]
    core = groups["core98"]
    outside = full - core
    assert core == base & full and len(core) == 98 and len(outside) == 7
    assert groups["pair"] == core | FOCUS and groups["rest"] == full - FOCUS
    cuts = {tuple(sorted(full - v)) for v in groups.values() if len(v) == 103}
    assert len(groups) == 24 and cuts == set(combinations(sorted(outside), 2))
    for label in MAIN:
        audit = pd.read_csv(OUT / "checks" / label / "audit.csv", dtype={"code": str})
        assert len(audit) == 106 and set(audit.code) == full | {"510300"}
        assert audit.days.eq(1437).all() and audit.reason.isna().all() and audit["last"].eq("2026-08-06").all()
    return groups


def check(table, groups):
    orders = read(ROOT / "v168/checks/turn7/orders.csv", index_col="day").order.str.split().to_dict()
    orders = {d: seq for d, seq in orders.items() if d <= CUTOFF}
    assert len(orders) == 59
    changes = []
    gains = []
    kept = {}
    for row in table.itertuples():
        hits, values = account_check(row, groups[row.pool], orders)
        if row.label != "continuous":
            bucket = kept.setdefault((row.pool, row.rule), {})
            assert not hits.keys() & bucket.keys()
            bucket.update(hits)
            for day, selected in hits.items():
                base = set(orders[day][:5])
                picked = set(selected.split())
                changes.append(dict(pool=row.pool, rule=row.rule, first=row.first, day=day, picks=selected,
                                    changed=len(base-picked), removed=" ".join(sorted(base-picked)),
                                    admitted=" ".join(sorted(picked-base))))
            if row.pool in MAIN:
                for c, value in values.items():
                    gains.append(dict(pool=row.pool, rule=row.rule, first=row.first, code=c, pnl=value))
        else:
            assert hits == kept[row.pool, row.rule]
    for name in groups:
        assert kept[name, "strict"] == kept[name, "sell"]
        assert kept[name, "strict"].keys() == orders.keys()
    targets = pd.DataFrame(changes)
    assert len(targets) == len(groups) * len(RULES) * 59
    return targets, pd.DataFrame(gains)


def report(table, groups, targets):
    refs = read(ROOT / "v234/blocks.csv")
    ref = refs[refs.pool.isin(["combined", "original"])].copy()
    ref["label"] = ref["first"]
    blocks = pd.concat([table[table.label != "continuous"], ref], ignore_index=True)
    old = read(ROOT / "v198/summary.csv")
    risk = continuous(table[table.label == "continuous"], old[old.variant == "full"].set_index(["pool", "rule"]))
    totals = []
    sensitivity = []
    per_block = []
    for rule in RULES:
        data = blocks[blocks.rule == rule]
        wide = aligned(data, set(groups) | {"combined", "original"})
        assert len(wide) == 52 and wide.index[-1] < CUTOFF and data.end.max() == CUTOFF
        prior = refs[(refs.rule == rule) & (refs.pool == "turn7")].set_index("first")
        pd.testing.assert_series_equal(prior.cash, wide.turn7, check_names=False, check_exact=True)
        contrasts = deltas(wide)
        for label, delta in contrasts.items():
            totals.append(dict(rule=rule, name=label, **contrast(delta)))
        per_block.append(pd.DataFrame(contrasts).rename_axis("first").reset_index().assign(rule=rule))
        for name, codes in groups.items():
            if len(codes) != 103:
                continue
            excluded = sorted(groups["turn7"] - codes)
            row = targets[(targets.pool == name) & (targets.rule == rule)]
            stats = contrast(wide[name] - wide.core98)
            sensitivity.append(dict(rule=rule, pool=name, drop_a=excluded[0], drop_b=excluded[1],
                                    changed_rounds=row.changed.gt(0).sum(), changed_seats=row.changed.sum(),
                                    vs_combined=(wide[name]-wide.combined).sum(),
                                    vs_turn7=(wide[name]-wide.turn7).sum(), **stats))
    cuts = pd.DataFrame(sensitivity).sort_values(["rule", "net", "pool"])
    cuts["rank_low"] = cuts.groupby("rule").net.rank(method="min").astype(int)
    return dict(continuous=risk, contrasts=pd.DataFrame(totals), cuts=cuts, blocks=pd.concat(per_block))


def attribute(gains, blocks):
    out = []
    for rule in RULES:
        data = gains[gains.rule == rule]
        values = data.pivot(index=["first", "code"], columns="pool", values="pnl").fillna(0.)
        ref = blocks[blocks.rule == rule].set_index("first")
        for name, left, right in (("pair", "pair", "core98"), ("rest", "rest", "core98"),
                                  ("turn7", "turn7", "core98"), ("pair_after_rest", "turn7", "rest"),
                                  ("rest_after_pair", "turn7", "pair")):
            diff = values[left] - values[right]
            total = diff.groupby(level="first").sum()
            assert total.index.equals(ref.index)
            for day, delta in total.items():
                equal(delta, ref.at[day, name])
            for c, subtotal in diff.groupby(level="code"):
                if subtotal.abs().sum() > 1e-6:
                    out.append(dict(rule=rule, name=name, code=c, net=subtotal.sum(),
                                    positive=(subtotal > 1e-6).sum(), negative=(subtotal < -1e-6).sum()))
    return pd.DataFrame(out)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    groups = members()
    table = read(OUT / "summary.csv")
    assert len(table) == 2504 and not table.duplicated(["pool", "rule", "label"]).any()
    targets, gains = check(table, groups)
    tables = report(table, groups, targets)
    tables["attribution"] = attribute(gains, tables["blocks"])
    tables["targets"] = targets
    tables["pnl"] = gains
    for name, frame in tables.items():
        frame.to_csv(OUT / (name + ".csv"), index=False)
    print(tables["continuous"].round(5).to_string(index=False))
    print(tables["contrasts"].round(2).to_string(index=False))
    print(tables["cuts"].groupby("rule").passes.sum())
