# 离线复核 python Stragety/Impulse/check_resets234.py。完成V234及次日续算后查资金和成对胜负、最大差额段和分组，见V234.md。
# 对同现金结果仅核对已结清净额，不汇总为连续账户。无真实交易。
from math import fsum
import pandas as pd
from block_reset_core import CAPITAL,CUTOFF,SPLIT
from main_data import ROOT

OUT = ROOT/"v234"/"matched51"


def audit(rows):
    calendar = pd.read_csv(ROOT/"v198/calendar.csv",index_col="day").flat
    cash = {}
    assert len(rows)==510 and rows.flat.all() and rows.due.eq(0).all()
    for row in rows.itertuples():
        assert row.first<=row.end<=CUTOFF and row.stage==("early" if row.end<=SPLIT else "recent")
        section = calendar.loc[row.first:row.end]
        assert len(section)==row.days and section.iloc[-1]
        assert row.first!="2021-07-27" and not section.iloc[:-1].any()
        name = OUT.parent/row.pool/row.rule/row.first
        day = pd.read_csv(name/"daily.csv",float_precision="round_trip")
        assert day.day.tolist()==list(section.index)
        closing = day.iloc[-1]
        assert closing.stranded==closing.due==closing.targets==0 and abs(closing.cash-closing.nav)<1e-7
        assert abs(closing.cash-CAPITAL-row.pnl)<1e-7
        assert day.missing.sum()==row.missing and day.stranded.sum()==row.stranded
        cash[row.first,row.pool,row.rule] = closing.cash
    assert len(cash)==510
    return cash


def pairs(cash):
    summary = pd.read_csv(OUT/"summary.csv")
    spreads = pd.read_csv(OUT/"spreads.csv")
    assert len(spreads)==408 and not spreads.duplicated(["other","rule","first"]).any()
    assert len(summary)==8 and not summary.duplicated(["other","rule"]).any()
    rows = []
    for r in summary.itertuples():
        values = spreads[(spreads.other==r.other)&(spreads.rule==r.rule)]
        delta = {}
        for s in values.itertuples():
            diff = cash[s.first,"original",s.rule]-cash[s.first,s.other,s.rule]
            assert abs(diff-s.delta)<1e-7
            delta[s.first] = diff
        ranking = sorted(delta,key=delta.get,reverse=True)
        assert len(ranking)==51 and r.best==ranking[0] and r.worst==ranking[-1]
        assert sum(v>1e-8 for v in delta.values())==r.wins
        assert abs(r.net-fsum(delta.values()))<1e-6
        assert abs(r.without_three-fsum(delta[d] for d in ranking[3:]))<1e-6
        n = next(j for j in range(52) if fsum(delta[d] for d in ranking[j:])<=1e-8)
        assert n==r.lose_lead and bool(r.passed)==(r.wins>=26 and r.without_three>0)
        for i,d in enumerate(ranking[:3],1):
            rows.append(dict(other=r.other,rule=r.rule,rank=i,first=d,delta=delta[d]))
    for key in ("stage","kind"):
        split = pd.read_csv(OUT/(key+".csv"))
        for other,rule in summary[["other","rule"]].values:
            g = split[(split.other==other)&(split.rule==rule)]
            t = summary[(summary.other==other)&(summary.rule==rule)].iloc[0]
            assert g.n.sum()==51 and abs(g.total.sum()-t.net)<1e-6 and g.wins.sum()==t.wins
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    checks = pd.read_csv(OUT.parent/"blocks.csv")
    follow = pd.read_csv(OUT.parent/"tail/detail.csv")
    assert len(follow)==10 and follow.next_flat.sum()==8 and follow.flat.all()
    assert follow[~follow.next_flat].pool.eq("E").all()
    assert checks.loc[~checks.flat,"first"].tolist()==["2021-07-27"]*2
    result = pairs(audit(checks[checks["first"]!="2021-07-27"]))
    result.to_csv(OUT/"top3.csv",index=False)
    print(result.groupby("first").size().sort_values(ascending=False))
