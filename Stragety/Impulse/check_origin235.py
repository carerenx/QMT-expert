# 离线复核 python Stragety/Impulse/check_origin235.py。无交易入口，见V235.md。
# 检查共有成分的十点合格顺序及独有股挤出名额，逐段核对两池同选的成交差。原阈值不变。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v235"
SOURCE = ROOT/"v234"
POOLS = ("original","combined","turn7")


def overlap(left,right,common):
    assert len(set(left))==len(left)>=5 and len(set(right))==len(right)>=5
    a = [c for c in left if c in common]
    b = [c for c in right if c in common]
    assert a==b
    x = [c for c in left[:5] if c in common]
    y = [c for c in right[:5] if c in common]
    assert x==a[:len(x)] and y==a[:len(y)]
    assert set(x)<=set(y) or set(y)<=set(x)
    return dict(common_in_original=len(x),common_in_alternative=len(y),
                extra_side="original" if len(x)>len(y) else "alternative" if len(y)>len(x) else "same",
                codes=" ".join(a[min(len(x),len(y)):max(len(x),len(y))]))


def inputs(pool):
    data = load(pool,OUT/"review")
    return set(data.market.codes[1:]),data.ranking


def seats(orders):
    baseline = pd.read_csv(SOURCE/"blocks.csv")
    used = baseline[(baseline.pool=="original")&(baseline.rule=="strict")&(baseline["first"]!="2021-07-27")]
    rows = []
    for item in used.itertuples():
        for other in POOLS[1:]:
            common = orders["original"][0]&orders[other][0]
            left = orders["original"][1]
            right = orders[other][1]
            assert left.keys()==right.keys()
            days = [day for day in left if item.first<=day<=item.end]
            assert len(days)==item.events
            for p in ("original",other):
                for rule in ("strict","sell"):
                    t = pd.read_csv(SOURCE/p/rule/item.first/"minutes.csv",index_col="day")
                    assert all(orders[p][1][d][:5]==t.at[d,"picks"].split() for d in days)
            for day in days:
                rows.append(dict(other=other,first=item.first,day=day,**overlap(left[day],right[day],common)))
    return pd.DataFrame(rows)


def check(frame):
    ledger = pd.read_csv(OUT/"accounts.csv",dtype={"code":str}).set_index(["pool","rule","first","code"])
    assert ledger.index.is_unique
    pieces = pd.read_csv(OUT/"changes.csv",dtype={"code":str})
    extra = {}
    for key,g in frame.groupby(["other","first"]):
        extra[key] = {c for s in g.codes for c in s.split()}
    rows = []
    for r in pieces.itertuples():
        k = (r.rule,r.first,r.code)
        a = ("original",)+k
        b = (r.other,)+k
        assert abs(r.original-(ledger.at[a,"pnl"] if a in ledger.index else 0.))<1e-6
        assert abs(r.alternative-(ledger.at[b,"pnl"] if b in ledger.index else 0.))<1e-6
        assert abs(r.change-r.original+r.alternative)<1e-6
        if r.kind.startswith("shared_"):
            assert r.code in extra[r.other,r.first] and (a in ledger.index)!=(b in ledger.index)
        if r.kind=="both":
            x = ledger.loc[a]
            y = ledger.loc[b]
            reason = "different_qty" if x.bought!=y.bought else "equal_net" if abs(r.change)<1e-6 else "equal_qty"
            if (x.bought==0)!=(y.bought==0):
                reason = "one_unfilled"
            rows.append(dict(other=r.other,rule=r.rule,first=r.first,code=r.code,reason=reason,change=r.change))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=3) as workers:
        frame = seats(dict(zip(POOLS,workers.map(inputs,POOLS),strict=True)))
    assert len(frame)==116 and not frame.duplicated(["other","day"]).any()
    result = check(frame)
    frame.to_csv(OUT/"ranks.csv",index=False)
    result.to_csv(OUT/"both.csv",index=False)
    print(frame.groupby(["other","extra_side"]).size())
    print(result.groupby(["other","rule","reason"]).change.agg(["size","sum"]).round(2))
