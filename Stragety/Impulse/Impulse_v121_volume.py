# 离线诊断 python Stragety/Impulse/Impulse_v121_volume.py。见 V121.md，无交易。
# V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 20日成交额中位至少1亿、3至90元、涨跌绝对值低于9.3%、10点有量。仅验证量额冲突。
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import numpy as np
import pandas as pd
from archive_core import ROOT,first,timings
from breadth_core import market
from priority_core import rankings,resolve_prefix
from paired_core import decide,parse_pair
from quotes94 import CODES,RAW as OLD
from snapshot115 import RAW,manifest
from validation_core import check_lock
from verify106 import audit,MORNING,read
from verify110 import FOLDER

OUT = ROOT/"v121"


def inspect_volume(code,day,minute,five):
    ref,vol,price,other = parse_pair(code,day,minute,five)
    symbol = ("sh" if code[0] in "56" else "sz")+code
    tick = next(r for r in minute["data"][symbol]["data"] if r["date"]==day.replace("-",""))["data"]
    amount = Decimal(tick[30].split()[3])-Decimal(tick[29].split()[3])
    bar = next(x for x in five if x["day"]==day+" 10:00:00")
    bottom = Decimal(bar["low"])*max(0,vol-100)
    top = Decimal(bar["high"])*(vol+100)
    if vol==0:
        return "zero_review"
    if amount<=0 or not bottom<=amount<=top:
        return "amount_review"
    return "pass"


def archive(folder,days):
    for c in CODES:
        minute = read(folder/f"{c}_minute.json")
        five = read(folder/f"{c}_five.json")
        for day in days:
            reason = inspect_volume(c,day,minute,five)
            yield dict(code=c,day=day,folder=str(folder.relative_to(ROOT)),reason=reason)


def change(tick,kind):
    before = tick[29].split()
    row = tick[30].split()
    if kind in ("volume","both"):
        row[2] = before[2]
    if kind in ("amount","both"):
        row[3] = before[3]
    if kind=="double":
        row[2] = str(2*int(row[2])-int(before[2]))
    tick[30] = " ".join(row)


def inject(folder,data):
    day = data["sessions"][-1]
    cache = {(c,k):read(folder/f"{c}_{k}.json") for c in CODES for k in ("minute","five")}
    def get(c,k):
        return cache[c,k]
    assert decide(data,get)["state"]["mode"]=="cash"
    for mode,factor in (("dip",.94),("jump",1.06)):
        def ticks(c):
            sym = ("sh" if c[0] in "56" else "sz")+c
            return next(r for r in get(c,"minute")["data"][sym]["data"] if r["date"]==day.replace("-",""))
        etf = ticks("510300")
        px = str(round(float(etf["prec"])*factor,3))
        row = etf["data"][30].split()
        row[1] = px
        etf["data"][30] = " ".join(row)
        bar = next(x for x in get("510300","five") if x["day"]==day+" 10:00:00")
        bar.update(close=px,high=px,low=px)
        base = decide(data,get)["state"]
        assert base["mode"]==mode and len(base["targets"])==5
        for c in base["targets"]:
            original = get(c,"minute")
            for kind in ("volume","both","amount","double","reference"):
                cache[c,"minute"] = deepcopy(original)
                r = ticks(c)
                if kind=="reference":
                    r["prec"] = str(Decimal(str(r["prec"]))+Decimal(".01"))
                    try:
                        decide(data,get)
                    except ValueError as exc:
                        assert str(exc)=="review reference price"
                        continue
                    raise AssertionError("reference passed")
                change(r["data"],kind)
                test = decide(data,get)
                reason = inspect_volume(c,day,get(c,"minute"),get(c,"five"))
                assert test["agreed"] and reason!="pass"
                target = test["state"]["targets"]
                assert (target!=base["targets"])==(kind in ("both","volume"))
                yield dict(day=day,mode=mode,code=c,kind=kind,reason=reason,changed=target!=base["targets"],
                           before=" ".join(base["targets"]),after=" ".join(target))
            cache[c,"minute"] = original


def exposure(label,days):
    m = market(label)
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    history = days[(days.pool==label)&days.stress].set_index("day")
    assert list(history.index)==list(m.days[m.days.year>=2021].strftime("%Y-%m-%d"))
    amount = m.amount.shift().rolling(20).median().to_numpy()
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",index_col=0,dtype=str)
    for day,r in history.iterrows():
        i = m.days.get_loc(day)
        px = m.bars[i,30,:,3]
        zero = m.bars[i,30,:,4]==0
        assert not zero[0]
        names = set(np.asarray(m.codes)[zero])
        critical = set(r.critical.split()) if r.required else set()
        assert len(critical)==r.required
        eligible = (amount[i]>=1e8)&(px>3)&(px<90)&(np.abs(px/m.reference[i]-1)<.093)
        changed = []
        if r.ranking>0:
            prior = dict(codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                         turnover=m.amount.iloc[i-20:i].to_numpy())
            order = rankings(prior)[r["mode"]]
            valid = set(np.asarray(m.codes)[eligible&~zero])
            base = resolve_prefix(order,valid.__contains__)
            assert base["targets"]==[c for c in expected.loc[day] if c!="cash"]
            assert base["depth"]==r.ranking
            for c in sorted(names&set(np.asarray(m.codes)[eligible])):
                if resolve_prefix(order,(valid|{c}).__contains__)["targets"]!=base["targets"]:
                    changed.append(c)
            assert set(changed)<=critical
        relevant = sorted(names&critical)
        silent = [c for c in relevant if m.bars[i,:31,m.codes.index(c),4].sum()==0]
        yield dict(pool=label,day=day,any_zero=bool(names),critical_zero=bool(names&critical),
                   candidate_zero=bool(changed),trigger=r.ranking>0,
                   altered=" ".join(changed),codes=" ".join(relevant),silent=" ".join(silent),
                   exit_zero=bool(names&set(r.exit_codes.split())) if r.exit else False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    second = audit()
    assert sha256(manifest()).hexdigest()=="a35c55b3b57bf3545e70b2d132c1819c624264a8ecebc39a31bfcadab9d0273c"
    timings(MORNING)
    timings(FOLDER)
    OUT.mkdir(exist_ok=True)
    sets = [(OLD,range(14,19)),(MORNING,[21]),(FOLDER,[22]),(RAW,range(21,26))]
    checks = pd.DataFrame([x for f,ds in sets for x in archive(f,[f"2026-12-{d}" for d in ds])])
    print(checks.reason.value_counts(),len(checks.drop_duplicates(["code","day"])))
    checks.to_csv(OUT/"checks.csv",index=False)
    faults = pd.DataFrame([x for f,data in ((MORNING,first()),(FOLDER,second)) for x in inject(f,data)])
    print(faults.groupby("kind").changed.agg(["sum","size"]))
    faults.to_csv(OUT/"faults.csv",index=False)
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    assert sha256((ROOT/"v119/days.csv").read_text(encoding="utf8").encode()).hexdigest()=="81c3c266af9d62d2193ea7bdaa752450ba3c52772aa39f63048818048ebfbebd"
    days = pd.read_csv(ROOT/"v119/days.csv",dtype={"critical":str,"exit_codes":str})
    result = pd.DataFrame([x for label in "ABCDEF" for x in exposure(label,days)])
    print(result.groupby("pool").sum(numeric_only=True))
    result.to_csv(OUT/"exposure.csv",index=False)
