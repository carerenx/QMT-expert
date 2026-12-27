# 离线复算 python Stragety/Impulse/check_tick175.py。无实盘入口，见V175.md。
# 以十进制交叉乘法重算510300信号和确认，核对持有期、实际信号改变、端点和压力分歧。
from decimal import Decimal,localcontext
from math import prod
import pandas as pd
from capital_core import POOLS,folder,compare
from main_data import ROOT
from omission_core import CASH,REFERENCES
from selection_core import market_cache

OUT = ROOT/"v175"


def mode_at(price,numerator,denominator):
    if price*numerator[9]<Decimal(".96")*denominator[9]:
        return "dip"
    if price*numerator[2]>Decimal("1.025")*denominator[2]:
        return "jump"
    return "cash"


def independent():
    audit = OUT/"independent"
    audit.mkdir(exist_ok=True)
    data,dates = market_cache(set(),audit)
    etf = data["510300"]
    close = [Decimal(str(v)) for v in etf["close"]]
    ref = [Decimal(str(v)) for v in etf["reference"]]
    table = {}
    for i in range(dates.get_loc("2021-01-06"),len(dates)):
        num = {n:prod(close[i-n:i]) for n in (2,9)}
        den = {n:prod(ref[i-n:i+1]) for n in (2,9)}
        for delta in (-1,0,1):
            price = Decimal(str(etf["bars"][i,30,3]))+Decimal(".001")*delta
            mode = mode_at(price,num,den)
            ok = False
            if i+2<len(dates):
                ok = prod(close[i:i+3])>price*prod(ref[i+1:i+3])*Decimal("1.000000000001")
            table[i,delta] = (mode,ok)
    return dates,table


def replay(dates,table,delta,only):
    i = dates.get_loc("2021-01-06")
    signals = {}
    adds = set()
    evaluated = set()
    while i<len(dates):
        d = str(dates[i].date())
        evaluated.add(i)
        mode,confirmed = table[i,delta if not only or d==only else 0]
        if mode!="cash":
            signals[d] = mode
        if mode=="dip" and confirmed and i+3<len(dates):
            adds.add(dates[i+3])
        i += {"dip":12,"jump":3,"cash":1}[mode]
    return signals,adds,evaluated


def verify():
    with localcontext() as context:
        context.prec = 80
        dates,table = independent()
    base,refill,choices = replay(dates,table,0,None)
    distances = pd.read_csv(OUT/"distances.csv")
    assert len(choices)*2==len(distances) and len(base)==60 and len(refill)==11
    assert not distances.duplicated(["day","delta"]).any()
    for r in distances.itertuples():
        i = dates.get_loc(r.day)
        assert i in choices and r.delta in (-1,1)
        assert r.original==table[i,0][0] and r.other==table[i,r.delta][0]
        assert r.change==(r.original!=r.other)
        assert r.flip==(r.original=="dip" and table[i,0][1]!=table[i,r.delta][1])
    results = pd.read_csv(OUT/"results.csv")
    changed = pd.read_csv(OUT/"events.csv")
    assert len(results)==10*(3+(distances.change|distances.flip).sum())
    for name,block in results.groupby("start"):
        assert len(block)==10 and not block.duplicated(["pool","flat_rule"]).any()
        first = block.iloc[0]
        only = first["only"] if pd.notna(first["only"]) else None
        signals,adds,evaluated = replay(dates,table,int(first.delta),only)
        assert block.decisions.eq(len(evaluated)).all() and block.events.eq(len(signals)).all()
        assert block["adds"].eq(len(adds)).all() and block.different_adds.eq(len(refill^adds)).all()
        expected = [(d,base.get(d,"-"),signals.get(d,"-")) for d in sorted(set(base)|set(signals))
                    if base.get(d)!=signals.get(d)]
        for pool in POOLS:
            edits = changed[(changed.pool==pool)&(changed.scenario==name)]
            assert list(edits[["day","original","other"]].itertuples(index=False,name=None))==expected
    for pool in POOLS:
        for rule in REFERENCES:
            def path(label):
                return folder(OUT/rule,label,CASH,pool,"1_long")
            compare(path("plus"),path("2024-09-13_1"))
    reference = results[results.start=="original"][["pool","flat_rule","final"]].rename(columns={"final":"base"})
    pairs = results.merge(reference,on=["pool","flat_rule"],validate="m:1")
    pairs["relative"] = pairs.final/pairs.base-1
    pairs.to_csv(OUT/"pairs.csv",index=False)
    print(pairs.groupby("start").relative.agg(["min","median","max"]).round(6).to_string())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    verify()
