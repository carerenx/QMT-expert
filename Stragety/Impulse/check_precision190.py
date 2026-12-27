# 离线核对 python Stragety/Impulse/check_precision190.py。无交易入口，见V190.md。
from decimal import Decimal,localcontext
from math import prod
import pandas as pd
from main_data import ROOT
from observation_core import VERSION
from omission_core import load
from paired_replay_core import quotes_at
from watch_review_core import preview,review

OUT = ROOT/"v190"


def dec(x):
    return Decimal(str(x))


def classify(prior,ref,price):
    with localcontext() as ctx:
        ctx.prec = 120
        for length,limit,branch in ((9,".96","dip"),(2,"1.025","jump")):
            price_product = prod(dec(a[0]) for a in prior["close"][-length:])*dec(price)
            reference_product = prod(dec(a[0]) for a in prior["reference"][-length:])*dec(ref)
            delta = price_product-Decimal(limit)*reference_product
            if (branch=="dip" and delta<0) or (branch=="jump" and delta>0):
                return branch
    return "cash"


def exercise(data,q,disputed):
    prices = data["prior"]["close"][-1]
    counters = {c:dict(one=v,old_ok=True) for c,v in zip(data["codes"],q["minute"]["volume"],strict=True)}
    # Synthetic no-action quotes isolate the boundary from unrelated stock references.
    for quote in q.values():
        quote.update(reference=prices,close=prices.copy())
        quote["close"][0] = float(disputed)
    try:
        review(data,q,counters)
    except ValueError as exc:
        assert str(exc)=="observed ETF rounding conflict",exc
    else:
        raise AssertionError("ambiguous price accepted")


def audit():
    inputs = load("original",OUT/"verify")
    m = inputs.market
    dates = m.days.strftime("%Y-%m-%d").tolist()
    rows = pd.read_csv(OUT/"etf.csv",keep_default_na=False,float_precision="round_trip")
    history = pd.read_csv(ROOT/"v177/original/strict/minutes.csv",keep_default_na=False,index_col="day")
    checks = []
    for item in rows.itertuples():
        day = item.day
        i = dates.index(day)
        prices = m.close[i-20:i].tolist()
        refs = m.reference[i-20:i].tolist()
        turnover = m.amount.iloc[i-20:i].to_numpy().tolist()
        p = dict(dates=dates[i-20:i],codes=m.codes,reference=refs,close=prices,turnover=turnover,upper=turnover)
        prev = history.loc[dates[i-1]] if i>dates.index("2021-01-06") else None
        state = dict(version=VERSION,codes=m.codes,date=dates[i-1],mode="cash" if prev is None else prev["mode"],
                     targets=[] if prev is None else prev.picks.split(),remaining=0 if prev is None else int(prev.left))
        assert item.fresh==(state["remaining"]==0)
        assert item.prior==prices[-1][0] and item.ref==m.reference[i,0] and item.close==m.bars[i,30,0,3],(day,item.prior,prices[-1][0],item.ref,m.reference[i,0],item.close,m.bars[i,30,0,3])
        assert classify(p,item.ref,item.close)==item.precise
        normalized = dict(p)
        for k in ("close","reference"):
            normalized[k] = [[round(v[0],3)] for v in p[k]]
        assert classify(normalized,round(item.ref,3),round(item.close,3))==item.normal_exact
        before = classify(p,item.prior,item.close)
        data = dict(prior=p,state=state,codes=m.codes,sessions=p["dates"]+[day])
        result = preview(data)
        bad = result.get("review_prices",[])
        if not item.fresh:
            assert result["assessment"]=="carry" and not bad
        else:
            expected = [s.split()[0] for s in item.pre_errors.split("|") if s]
            assert [dec(v) for v in bad]==[dec(v) for v in expected]
            for label,mode in result["examples"].items():
                exact = classify(p,item.prior,label)
                if mode=="needs_review":
                    assert label in bad
                    exercise(data,quotes_at(m,i),label)
                elif mode!="outside_review_range":
                    assert exact==mode,(day,item.prior,prices[-1][0],label,exact,mode)
        if item.fresh:
            rounded = dict(p)
            for field in ("close","reference"):
                rounded[field] = [[round(v[0],3)]+v[1:] for v in p[field]]
            variant = preview(dict(data,prior=rounded))
            assert [dec(v) for v in variant["review_prices"]]==[dec(s.split()[0]) for s in item.snapped_errors.split("|") if s]
        checks.append(dict(day=day,status=result["assessment"],disputed=" ".join(bad),
                           actual=item.precise,without_ex_reference=before,reference_changed=item.ex_date))
    return pd.DataFrame(checks)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    result = audit()
    result.to_csv(OUT/"review.csv",index=False)
    print(result.groupby("status").size().to_string())
    print(result[result.reference_changed].to_string(index=False))
