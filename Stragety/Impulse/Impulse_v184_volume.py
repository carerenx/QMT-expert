# 离线诊断 python Stragety/Impulse/Impulse_v184_volume.py。无实盘入口，见V184.md。
# 比较09:55至10点累计量差和五分钟股数，容差100股。模拟宽基十日跌超4%优先20日高波动五股12日，
# 三日涨超2.5%取滞后动量五股3日。成交额中位至少1亿元、有量、3至90元、绝对涨跌低于9.3%。不成交。
from decimal import Decimal
import pandas as pd
from archive_input_core import DAYS,archives,closing_bars,morning,seed,verify_inputs
from observation_core import VERSION
from paired_journal_core import COLUMNS
from priority_core import rankings,resolve_prefix,feasible
from quotes94 import CODES,RAW as OLD
from rolling_core import bounded
from snapshot115 import RAW
from window_volume_core import window,measure,disturb

OUT = RAW.parents[1]/"v184"
EARLY = [f"2026-12-{d}" for d in range(14,19)]


def clean():
    for day in EARLY+DAYS:
        if day in EARLY:
            folder = OLD
            label = "retrospective94"
        else:
            folder,_,label = archives(day)
        for c in CODES:
            data,bar = window(folder,c,day)
            info = measure(data,bar)
            yield dict(day=day,code=c,source=label,**info)


def eligibility(quote):
    valid = {}
    for j,c in enumerate(CODES[1:],1):
        px = quote["close"][j]
        ref = quote["reference"][j]
        valid[c] = 3<px<90 and abs(px/ref-1)<.093 and quote["volume"][j]>0
    return valid


def scenarios(prior,quotes,day,mode):
    state = dict(codes=CODES,version=VERSION,date=prior["dates"][-1],mode="cash",targets=[],remaining=0)
    results = []
    for q in quotes.values():
        price = float(Decimal(str(q["reference"][0]))*(Decimal(".94") if mode=="dip" else Decimal("1.06")))
        fake = dict(q,close=[price]+q["close"][1:])
        results.extend(bounded(CODES,prior["dates"]+[day],prior,state,fake))
    assert all(r["state"]["mode"]==mode for r in results)
    picks = [r["state"]["targets"] for r in results]
    return picks[0] if all(v==picks[0] for v in picks) else None


def diagnose():
    bars = seed()
    for day in DAYS:
        prior = dict(codes=CODES,dates=[r["day"] for r in bars],**{k:[r[k] for r in bars] for k in COLUMNS})
        pre = rankings(prior)
        folder,_,source = archives(day)
        q = morning(day,bars[-1]["close"])
        reference = dict(zip(CODES,q["minute"]["reference"],strict=True))
        left = eligibility(q["minute"])
        right = eligibility(q["five"])
        after = closing_bars(day,bars[-1]["close"])
        assert after["minute"]==after["five"]
        bars = bars[1:]+[after["minute"]]
        for mode,order in pre.items():
            base = scenarios(prior,q,day,mode)
            case = dict(day=day,source=source,mode=mode)
            if base is None:
                yield "cases",dict(**case,agreed=False)
                continue
            first = resolve_prefix(order,left.get)
            clipped = resolve_prefix(feasible(order,reference),left.get)
            assert rankings(dict(prior,upper=prior["turnover"]))[mode]==order
            assert first["targets"]==clipped["targets"]==base==resolve_prefix(order,right.get)["targets"]
            assert len(base)==5
            yield "cases",dict(**case,agreed=True,eligible=sum(left.values()),different=sum(left[c]!=right[c] for c in left),
                               depth=first["depth"],verified_depth=clipped["depth"],targets=" ".join(base))
            for c in base:
                j = CODES.index(c)
                raw,bar = window(folder,c,day)
                original = measure(raw,bar)
                assert original["one"]==q["minute"]["volume"][j]==q["five"]["volume"][j]>0
                for kind in ("freeze","double","shift"):
                    result = measure(disturb(raw,kind),bar)
                    revised = {}
                    for source_key,quote in q.items():
                        vol = quote["volume"].copy()
                        vol[j] = result["one"]
                        revised[source_key] = dict(quote,volume=vol)
                    updated = scenarios(prior,revised,day,mode)
                    yield "faults",dict(**case,code=c,kind=kind,base_ok=original["new_ok"],old_base_ok=original["old_ok"],
                                        new_ok=result["new_ok"],old_ok=result["old_ok"],before=original["gap"],
                                        after=result["gap"],agreed=updated is not None,
                                        changed=updated!=base if updated is not None else None,
                                        replacement=" ".join(v for v in updated if v not in base) if updated else "")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    verify_inputs()
    observed = pd.DataFrame(clean())
    assert len(observed)==1060 and not observed.duplicated(["day","code"]).any()
    rows = dict(cases=[],faults=[])
    for key,row in diagnose():
        rows[key].append(row)
    cases = pd.DataFrame(rows["cases"])
    faults = pd.DataFrame(rows["faults"])
    assert len(cases)==10 and len(faults)==15*cases.agreed.sum()
    OUT.mkdir(parents=True,exist_ok=True)
    for name,df in (("observed",observed),("cases",cases),("faults",faults)):
        df.to_csv(OUT/(name+".csv"),index=False)
    print(observed.groupby("source")[["old_ok","new_ok"]].sum().to_string())
    print(cases.to_string(index=False))
    if len(faults):
        print(faults.groupby("kind")[["base_ok","new_ok","old_ok","agreed","changed"]].sum().to_string())
