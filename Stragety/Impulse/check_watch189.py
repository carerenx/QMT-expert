# 离线复核 python Stragety/Impulse/check_watch189.py。2026年12月原档及合成方向，见V189.md，无交易。
from copy import deepcopy
from decimal import Decimal
import pandas as pd

from archive_input_core import DAYS,archives,closing_bars,seed,verify_inputs
from observation_core import VERSION
from paired_journal_core import COLUMNS
from quotes94 import CODES
from snapshot115 import RAW
from watch_review_core import preview,review,sources

OUT = RAW.parents[1]/"v189"


def inject(data,q,checks,expected):
    day = data["sessions"][-1]
    for mode,factor in (("dip",".94"),("jump","1.06")):
        original = deepcopy(q)
        for item in original.values():
            item["close"][0] = float(Decimal(str(item["reference"][0]))*Decimal(factor))
        result = review(data,original,checks)
        targets = result["state"]["targets"]
        assert targets==expected.at[(day,mode),"targets"].split()
        assert result["state"]["mode"]==mode and len(targets)==5 and not result["review"]
        for j,c in enumerate(CODES[1:],1):
            assert checks[c]["one"]>0
            altered = deepcopy(original)
            for quote in altered.values():
                quote["volume"][j] = 0
            counters = dict(checks)
            counters[c] = dict(checks[c],one=0,old_ok=False)
            observed = review(data,altered,counters)
            changed = targets!=observed["state"]["targets"]
            assert changed==(c in targets)
            assert observed["review"]==([c] if changed else [])
            yield dict(day=day,mode=mode,code=c,changed=changed,assessment=observed["assessment"])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    expected = pd.read_csv(RAW.parents[1]/"v184/cases.csv",index_col=["day","mode"])
    anchors = verify_inputs()
    bars = seed()
    state = dict(mode="cash",targets=[],codes=CODES,version=VERSION,date=bars[-1]["day"],remaining=0)
    rows = []
    levels = []
    for day in DAYS:
        prior = dict(codes=CODES,dates=[r["day"] for r in bars],**{k:[r[k] for r in bars] for k in COLUMNS})
        data = dict(prior=prior,codes=CODES,sessions=prior["dates"]+[day],state=state)
        guide = preview(data)
        q,checks = sources(archives(day)[0],day,CODES)
        base = review(data,q,checks)
        state = base["state"]
        assert state["mode"]=="cash" and not base["review"] and not state["targets"]
        assert set(base["eligible"].values())=={expected.at[(day,"dip"),"eligible"]}
        levels.append(dict(day=day,source=archives(day)[2],low=guide["dip_below"],high=guide["jump_above"],
                           grid=guide["examples"],assessment=base["assessment"],eligible=base["eligible"]["minute_upper"]))
        rows.extend(inject(data,q,checks,expected))
        bars = bars[1:]+[closing_bars(day,bars[-1]["close"])["minute"]]
        if day in anchors:
            assert state==anchors[day]["state"]
        print("verified",day,len(rows),flush=True)
    tests = pd.DataFrame(rows)
    assert len(tests)==1050 and tests.changed.sum()==50
    OUT.mkdir(exist_ok=True)
    tests.to_csv(OUT/"injections.csv",index=False)
    pd.DataFrame(levels).to_csv(OUT/"history.csv",index=False)
    print(tests.groupby(["changed","assessment"]).size().to_string())
