# -*- coding: utf-8 -*-
# 离线检查 python Stragety/Impulse/check_subsets240.py。须先通过V239、V240回放，见V240.md。
# 分段核对重复交易账，再汇总所有加入顺序下的边际和平均贡献，没有选优或实盘入口。
from math import factorial
from pathlib import Path

import pandas as pd

from block_reset_core import SPLIT
from subset_effect_core import DEST, choices, layout, margin
from supplement_core import OUT, RULES
from supplement_report_core import equal, rows


def verify_reuse(groups, plan, cases):
    saved = pd.read_csv(OUT / "summary.csv", float_precision="round_trip")
    saved = saved[saved.label != "continuous"]
    assert len(saved) == 2496 and saved.flat.all()
    assert not saved.duplicated(["pool", "rule", "first"]).any()
    lookup = {frozenset(v): k for k, v in groups.items()}
    pool = pd.read_csv(OUT / "members.csv", dtype=str)
    masks = {k: lookup[frozenset(pool[k].dropna())] for k in pool}
    keys = plan.set_index(["first", "mask"]).rep.to_dict()
    reference = cases.set_index(["first", "rep", "rule"])
    matched = set()
    for r in saved.itertuples():
        rep = keys[r.first, masks[r.pool]]
        key = (r.first, rep, r.rule)
        ref = reference.loc[key]
        assert ref.end == r.end and ref.events == r.events
        for field in ("pnl", "amount", "cost", "dd", "orders", "fills", "missing", "stranded"):
            equal(ref[field], getattr(r, field))
        a = OUT / r.pool / r.rule / r.first
        b = DEST / ref.pool / r.rule / r.first
        for name in ("daily.csv", "orders.csv", "fills.csv", "by_code.csv"):
            assert (a / name).read_bytes() == (b / name).read_bytes(), (key, r.pool, name)
        prior = rows(a / "minutes.csv")
        for line in prior:
            assert line["pool"] == r.pool
            line["pool"] = ref.pool
        assert prior == rows(b / "minutes.csv")
        matched.add(key)
    assert set(saved.pool) == set(masks) and len(set(masks.values())) == 24
    return matched


def contributions(plan, cases, names, rule, orders, groups):
    by_code = {}
    for row in cases[cases.rule == rule].itertuples():
        assert row.pool == f"set{row.rep:03d}" and row.flat and row.cash == row.equity
        folder = DEST / row.pool / rule / row.first
        data = rows(folder / "by_code.csv")
        pnl = {r["code"]: float(r["pnl"]) for r in data}
        assert len(pnl) == len(data) and pnl.keys() <= groups[row.rep]
        equal(sum(pnl.values()), row.pnl)
        assert sum(row.first <= d <= row.end for d in orders) == row.events
        by_code[row.first, row.rep] = pnl
    table = plan.merge(cases[cases.rule == rule], on=["first", "end", "rep"], how="left", validate="many_to_one")
    assert len(table) == 128*52 and table.pnl.notna().all()
    def wide(series):
        return table.assign(value=series).pivot(index="first", columns="mask", values="value").sort_index(axis=1)
    pnl = wide(table.pnl)
    direct = {}
    for name in names:
        amounts = [by_code[d, r].get(name, 0.) for d, r in zip(table["first"], table.rep, strict=True)]
        direct[name] = wide(amounts)
    return margin(pnl, direct, names, rule)


def summarize(detail, per_block, rank):
    result = []
    for (rule, code), table in detail.groupby(["rule", "code"]):
        assert len(table) == table.base.nunique() == 64 and table.paths.sum() == factorial(7)
        piece = per_block[(per_block.rule == rule) & (per_block.code == code)]
        assert len(piece) == piece["first"].nunique() == 52
        early = piece["first"] <= SPLIT
        for key in ("net", "direct", "other"):
            equal((table[key]*table.paths).sum()/factorial(7), piece[key].sum())
            equal(table.groupby("size")[key].mean().mean(), piece[key].sum())
        result.append(dict(rule=rule, code=code, turnover_rank=rank[code], net=piece.net.sum(),
                           direct=piece.direct.sum(), other=piece.other.sum(), early=piece[early].net.sum(),
                           recent=piece[~early].net.sum(), minimum=table.net.min(), maximum=table.net.max(),
                           alone=table.loc[table.base == 0, "net"].item(), last=table.loc[table["size"] == 6, "net"].item(),
                           positive=(table.net > 1e-6).sum(), robust=(table.without_three > 1e-6).sum(),
                           best=piece.loc[piece.net.idxmax(), "first"], best_net=piece.net.max(),
                           without_three=piece.net.sum()-piece.net.nlargest(3).sum()))
    return pd.DataFrame(result).sort_values(["rule", "net"], ascending=[True, False])


def main():
    groups, names = choices()
    plan, orders = layout(groups)
    pd.testing.assert_frame_equal(plan, pd.read_csv(DEST / "plan.csv"))
    cases = pd.read_csv(DEST / "cases.csv", float_precision="round_trip")
    assert len(cases) == 2*len(plan.drop_duplicates(["first", "picks"])) and cases.flat.all()
    assert not cases.duplicated(["first", "rep", "rule"]).any()
    matched = verify_reuse(groups, plan, cases)
    print("V239 independent accounts checked", 2496, "unique matched", len(matched), "of", len(cases))
    extra = cases[[((r.first, r.rep, r.rule) not in matched) for r in cases.itertuples()]]
    extra.to_csv(DEST / "extra.csv", index=False)
    results = [contributions(plan, cases, names, r, orders, groups) for r in RULES]
    detail = pd.concat([item[0] for item in results], ignore_index=True)
    per_block = pd.concat([item[1] for item in results], ignore_index=True)
    ordered = pd.read_csv(Path(__file__).with_name("V210_pools.csv"), dtype=str).turn7.tolist()[98:]
    summary = summarize(detail, per_block, {c: i for i, c in enumerate(ordered, 1)})
    old = pd.read_csv(OUT / "blocks.csv")
    for item in old.itertuples():
        piece = per_block[(per_block.rule == item.rule) & (per_block["first"] == item.first)]
        assert len(piece) == 7
        equal(piece.net.sum(), item.turn7)
    for key, table in (("summary", summary), ("detail", detail), ("by_block", per_block)):
        table.to_csv(DEST / (key + ".csv"), index=False)
    print(summary.round(2).to_string(index=False))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
