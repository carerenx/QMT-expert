# 离线事后归因 python Stragety/Impulse/attribute134.py。仅原池空目标延长、压力长延迟，见 V134.md。
from itertools import combinations,permutations
from math import factorial
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from delayed_core import run
from exit_core import separate,audit

OUT = ROOT/"v134"
DEST = OUT/"attribution"


def split_effect(codes,values):
    result = {c:0. for c in codes}
    for order in permutations(codes):
        mask = frozenset()
        for code in order:
            nxt = mask|{code}
            result[code] += (values[nxt]-values[mask])/factorial(len(codes))
            mask = nxt
    assert abs(sum(result.values())-values[frozenset(codes)]+values[frozenset()])<1e-6
    return result


def study():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    m = market("A")
    assert m.days[0]>=pd.Timestamp("2020-01-01") and m.days[-1]==pd.Timestamp("2026-08-06")
    plans = pd.read_csv(ROOT/"v81/A/base/targets.csv",index_col=0,dtype=str,parse_dates=True)
    assert len(plans)==1355 and plans.index.equals(m.days[m.days.year>=2021])
    book = pd.read_csv(OUT/"empty/sell/A/1_long/flat.csv",dtype={"code":str})
    codes = sorted(set(book.code))
    assert codes==["000960","002044","600111"]
    rows = []
    values = {}
    for k in range(4):
        for names in combinations(codes,k):
            mask = frozenset(names)
            folder = DEST/("_".join(names) or "none")
            row = run(m,True,"long",plans,folder,separate,lambda targets:not targets,
                      flat_rule="sell",flat_codes=mask)
            path = folder/"A/1_long"
            audit(pd.read_csv(path/"orders.csv",dtype={"code":str}),"long")
            if k in (0,3):
                base = OUT/"empty"/("sell" if k else "strict")/"A/1_long"
                for f in ("daily.csv","orders.csv"):
                    assert (base/f).read_bytes()==(path/f).read_bytes()
            values[mask] = row["final"]
            rows.append(row)
    pd.DataFrame(rows).to_csv(DEST/"paths.csv",index=False)
    effects = split_effect(codes,values)
    data = []
    for code in codes:
        data.append(dict(code=code,effect=effects[code],alone=values[frozenset([code])]-values[frozenset()],
                         last=values[frozenset(codes)]-values[frozenset(codes)-{code}]))
    pd.DataFrame(data).to_csv(DEST/"effects.csv",index=False)
    print(pd.DataFrame(data))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    study()
