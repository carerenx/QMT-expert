# 离线复核 python Stragety/Impulse/check_queue200.py。见V200.md，不改动前瞻资料，不采集。
from copy import deepcopy
from decimal import Decimal
import json
import pandas as pd
from archive_input_core import DAYS,archives,closing_bars,seed,verify_inputs
from observation_core import VERSION
from paired_journal_core import COLUMNS
from quotes94 import CODES
from snapshot115 import RAW
from watch_queue_core import initial,prepare_day,explain
from watch_review_core import sources

BASE = RAW.parents[1]
OUT = BASE/"v200"


def replay():
    expected = pd.read_csv(BASE/"v184/cases.csv",index_col=["day","mode"])
    verify_inputs()
    bars = seed()
    for day in DAYS:
        prior = dict(codes=CODES,dates=[r["day"] for r in bars],**{k:[r[k] for r in bars] for k in COLUMNS})
        if day==DAYS[0]:
            watch = initial(prior)
        state = dict(mode="cash",targets=[],codes=CODES,version=VERSION,date=bars[-1]["day"],remaining=0)
        data = dict(prior=prior,codes=CODES,sessions=prior["dates"]+[day],state=state)
        plan = prepare_day(data,watch)
        watch = plan["watch"]
        quotes,checks = sources(archives(day)[0],day,CODES)
        real = explain(data,plan,quotes,checks)
        assert not real["checks"] and not real["targets"] and real["mode"]=="cash"
        for mode,ratio in (("dip",".94"),("jump","1.06")):
            changed = deepcopy(quotes)
            for q in changed.values():
                q["close"][0] = float(Decimal(str(q["reference"][0]))*Decimal(ratio))
            result = explain(data,plan,changed,checks)
            assert result["targets"]==expected.at[(day,mode),"targets"].split()
            assert len(result["checks"])==4
            for source,items in result["checks"].items():
                assert [s["code"] for s in items if s["status"]=="selected"]==result["targets"]
                yield dict(day=day,source=source,scenario=mode,depth=len(items),outside=len(result["outside"]),
                           candidates=len(watch),targets=" ".join(result["targets"]))
        bars = bars[1:]+[closing_bars(day,bars[-1]["close"])["minute"]]


def prior_check():
    prior = json.loads((RAW.parent/"reconstruction.json").read_bytes())["prior"]
    week = initial(prior)
    assert week==pd.read_csv(BASE/"v186/priority.csv",dtype={"code":str}).code.tolist()
    old = pd.read_csv(BASE/"v196/preview.csv",dtype={"code":str})
    state = dict(mode="cash",targets=[],codes=CODES,version=VERSION,date=prior["dates"][-1],remaining=0)
    data = dict(prior=prior,codes=CODES,sessions=prior["dates"]+["2026-12-28"],state=state)
    plan = prepare_day(data,week)
    for (bound,mode),group in old.groupby(["bound","mode"]):
        assert plan["queues"][bound][mode]["order"]==group.code.tolist()
    assert not plan["added"] and not plan["uncertain"]
    return plan


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    plan = prior_check()
    rows = pd.DataFrame(replay())
    assert len(rows)==40 and not rows.duplicated(["day","scenario","source"]).any()
    OUT.mkdir(exist_ok=True)
    rows.to_csv(OUT/"synthetic.csv",index=False)
    (OUT/"initial.json").write_text(json.dumps(plan,sort_keys=True,indent=2),encoding="utf8")
    print(rows.groupby("scenario").agg(depth=("depth","max"),outside=("outside","max")))
