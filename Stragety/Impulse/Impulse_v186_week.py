# 离线诊断 python Stragety/Impulse/Impulse_v186_week.py。无交易入口，见V186.md。
# 周前用20日已知收益为随后5个交易日各算两榜前10名并集，不预判方向。宽基10点十日跌超4%优先高波动
# 五股12日，三日涨超2.5%按滞后动量五股3日。实际仍需核实成交额、成交量、3至90元、涨跌绝对值低于9.3%。
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import load
from weekly_order_core import week_groups,prepare,extend

OUT = ROOT/"v186"
METHODS = ("week","control","base","update","expand")


def asof(m,first,horizon):
    i = m.days.get_loc(first)
    assert i>=20
    return prepare(m.codes,m.close[i-20:i],m.reference[i-20:i],horizon)


def evaluate(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    days = m.days.strftime("%Y-%m-%d").tolist()
    start = days.index("2021-01-04")
    assert days[0]=="2020-09-01" and days[-1]=="2026-08-06" and len(days)-start==1355
    calendar = week_groups(days[start:])
    labels = pd.read_csv(ROOT/"v177"/pool/"strict/minutes.csv",index_col="day",keep_default_na=False)
    old = pd.read_csv(ROOT/"v185/checks"/pool/"daily.csv",keep_default_na=False)
    baseline = old.query("lead==1 and method=='projected'").set_index("day")
    weeks = []
    events = []
    for monday,dates in calendar.items():
        first = dates[0]
        origin = days[days.index(first)-1]
        assert origin<monday and 1<=len(dates)<=5
        plan = asof(m,first,5)
        assert plan["base"]==baseline.at[first,"watch"].split() and baseline.at[first,"asof"]==origin
        fixed = {k:plan[k] for k in METHODS[:3]}
        summary = dict(pool=pool,week_start=monday,asof=origin,sessions=len(dates),last=dates[-1],
                       partial=dates[-1]==days[-1],events=0,updated_asof="")
        counts = {name:[] for name in METHODS}
        for h,day in enumerate(dates,1):
            if h==3:
                revision = asof(m,day,3)
                assert revision["base"]==baseline.at[day,"watch"].split()
                summary["updated_asof"] = dates[1]
            elif h==1:
                revision = None
            update,expand = extend(plan,revision)
            methods = dict(fixed,update=update,expand=expand)
            assert len(update)==len(expand) and set(plan["week"])<=set(update)
            if day not in inputs.ranking:
                continue
            targets = inputs.ranking[day][:5]
            assert targets==labels.at[day,"picks"].split()
            mode = labels.at[day,"mode"]
            assert labels.at[day,"left"]=={"jump":2,"dip":11}[mode]
            item = dict(pool=pool,week_start=monday,day=day,asof=origin,mode=mode,lead=h,picks=" ".join(targets))
            summary["events"] += 1
            for name,watch in methods.items():
                missing = [c for c in targets if c not in watch]
                item[name] = 5-len(missing)
                item[name+"_miss"] = " ".join(missing)
                counts[name].append(item[name])
            events.append(item)
        for name,watch in methods.items():
            summary[name] = " ".join(watch)
            summary[name+"_size"] = len(watch)
            summary[name+"_hits"] = sum(counts[name])
            summary[name+"_all"] = int(bool(counts[name]) and min(counts[name])==5)
        weeks.append(summary)
    assert len(events)==60 and [r["day"] for r in events]==list(inputs.ranking)
    return weeks,events


def preview():
    raw = (ROOT/"v115/reconstruction.json").read_bytes()
    assert sha256(raw).hexdigest()=="eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
    prior = json.loads(raw)["prior"]
    assert prior["dates"][-1]=="2026-12-25"
    data = prepare(prior["codes"],prior["close"],prior["reference"],5)
    names = pd.read_csv(Path(__file__).with_name("original105.csv"),dtype=str).set_index("code")
    old = pd.read_csv(ROOT/"v185/conditional.csv",dtype={"code":str})
    assert set(old[(old.lead<=5)&old.focus].code)==set(data["week"])
    rows = []
    for c in data["week"]:
        row = dict(asof=prior["dates"][-1],code=c,name=names.at[c,"name"],label=names.at[c,"label"])
        for mode in ("dip","jump"):
            flags = [str(i) for i,r in enumerate(data["ranks"],1) if c in r[mode][:10]]
            row[mode] = " ".join(flags)
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT/"priority.csv",index=False,encoding="utf-8-sig")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(max_workers=5) as workers:
        records = list(workers.map(evaluate,POOLS))
    weekly = pd.DataFrame([w for group in records for w in group[0]])
    events = pd.DataFrame([e for group in records for e in group[1]])
    assert not events.duplicated(["pool","day"]).any() and events.day.nunique()==60
    assert weekly.groupby("pool").sessions.sum().eq(1355).all()
    assert not weekly.duplicated(["pool","week_start"]).any()
    assert len(weekly.merge(events,on=["pool","week_start","asof"],validate="one_to_many"))==len(events)
    assert weekly.week_size.eq(weekly.control_size).all() and weekly.update_size.eq(weekly.expand_size).all()
    assert events.loc[events.lead<=2,"update"].equals(events.loc[events.lead<=2,"week"])
    assert events["update"].ge(events.week).all() and events.week.ge(events.base).all()
    weekly.to_csv(OUT/"weekly.csv",index=False)
    events.to_csv(OUT/"events.csv",index=False)
    preview()
    print(events.groupby("pool")[list(METHODS)].sum().to_string())
    print(weekly.groupby("pool")[[k+"_all" for k in METHODS]].sum().to_string())
