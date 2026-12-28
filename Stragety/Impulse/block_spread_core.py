"""V234. Compare net changes over fully matched flat windows."""
import pandas as pd
from block_reset_core import contribution


def comparisons(frame,dest):
    assert frame.flat.all() and frame.due.eq(0).all()
    assert not frame.duplicated(["pool","rule","first"]).any()
    dest.mkdir(exist_ok=True,parents=True)
    changes = []
    summaries = []
    for rule in ("strict","sell"):
        t = frame[frame.rule==rule]
        groups = {p:g.set_index("first").sort_index() for p,g in t.groupby("pool")}
        base = groups.pop("original")
        for pool,other in groups.items():
            keys = ["end","stage","kind","days","events"]
            pd.testing.assert_frame_equal(base[keys],other[keys])
            values = base[keys].copy()
            values["rule"] = rule
            values["other"] = pool
            values["delta"] = base.pnl-other.pnl
            values["old_spread"] = base.prior_gain-other.prior_gain
            changes.append(values.reset_index())
            row = contribution(values.delta)
            row["passed"] = bool(row["wins"]>row["n"]/2 and row["without_three"]>0)
            row["sept"] = values.at["2024-09-13","delta"]
            row["old_wins"] = (values.old_spread>1e-12).sum()
            row["flips"] = (values.old_spread*values.delta<0).sum()
            summaries.append(dict(other=pool,rule=rule,**row))
    table = pd.concat(changes,ignore_index=True)
    table.to_csv(dest/"spreads.csv",index=False)
    for field in ("stage","kind"):
        parts = table.groupby(["other","rule",field]).delta.agg(n="size",total="sum",wins=lambda s:(s>1e-8).sum())
        parts.to_csv(dest/(field+".csv"))
    summary = pd.DataFrame(summaries)
    summary.to_csv(dest/"summary.csv",index=False)
    print(summary.round(2).to_string(index=False))
