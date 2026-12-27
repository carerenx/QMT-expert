# 离线诊断 python Stragety/Impulse/Impulse_v185_lead.py。只排条件观察顺序，不买卖，见V185.md。
# 10点十日跌超4%优先20日高波动五股12日，三日涨超2.5%滞后动量五股3日。实际须有量、
# 3至90元、绝对涨跌低于9.3%、20日成交额中位至少1亿。提前1至11日只用可见区间，两榜各取10名并集。
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

import pandas as pd
from capital_core import POOLS
from lead_order_core import lists,combine
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v185"
LEADS = (1,3,5,10,11)
DEPTHS = (5,10,20)


def measure(pool,day,asof,lead,method,ranks,mode,picks,matched):
    actual = ranks[mode]
    required = max(actual.index(c)+1 for c in picks)
    expanded = combine(ranks,len(actual))
    for k in DEPTHS:
        names = combine(ranks,k)
        hit = [c for c in picks if c in names]
        missed = [c for c in picks if c not in names]
        equal = expanded[:matched[k]]
        single = len(set(picks)&set(actual[:k]))
        assert names==expanded[:len(names)] and single<=len(hit)
        yield dict(pool=pool,day=day,mode=mode,asof=asof,lead=lead,method=method,k=k,n=len(actual),
                   size=len(names),hits=len(hit),all_five=int(not missed),single=single,single_full=int(single==5),
                   random_hits=5*len(names)/len(actual),need=required,budget=len(equal),
                   equal_hits=len(set(picks)&set(equal)),equal_all=int(set(picks)<=set(equal)),
                   picks=" ".join(picks),missed=" ".join(missed),watch=" ".join(names))


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    days = m.days.strftime("%Y-%m-%d").tolist()
    start = days.index("2021-01-04")
    assert days[0]=="2020-09-01" and start>=30 and days[-1]=="2026-08-06"
    events = pd.read_csv(ROOT/"v177"/pool/"strict/minutes.csv",index_col="day",keep_default_na=False)
    events = events[(events["mode"].eq("dip")&events.left.eq(11))|(events["mode"].eq("jump")&events.left.eq(2))]
    assert list(events.index)==list(inputs.ranking) and len(events)==60
    for d,item in events.iterrows():
        assert item.picks.split()==inputs.ranking[d][:5]
    records = []
    routine = []
    for i in range(start,len(days)):
        day = days[i]
        for h in LEADS:
            end = i-h+1
            close = m.close[end-20:end]
            ref = m.reference[end-20:end]
            projected = lists(m.codes,close,ref,h)
            rolling = lists(m.codes,close,ref,1)
            sizes = {k:len(combine(projected,k)) for k in DEPTHS}
            for method,ranks in (("projected",projected),("rolling",rolling)):
                routine.append(dict(pool=pool,asof=days[end-1],day=day,lead=h,method=method,
                                    size=len(combine(ranks,10)),watch=" ".join(combine(ranks,10))))
                if day not in events.index:
                    continue
                item = events.loc[day]
                records.extend(measure(pool,day,days[end-1],h,method,ranks,item["mode"],item.picks.split(),sizes))
            # Audit against later values only after the lists for this horizon have been stored.
            at_close = lists(m.codes,m.close[i-20:i],m.reference[i-20:i],1)
            assert projected["jump"]==at_close["jump"]
            if h==1:
                assert rolling==projected==at_close
            if day in inputs.ranking:
                actual = inputs.ranking[day]
                eligible = set(actual)
                assert [c for c in at_close[events.at[day,"mode"]] if c in eligible]==actual
    assert len(records)==60*len(LEADS)*2*len(DEPTHS)
    assert len(routine)==1355*len(LEADS)*2
    pd.DataFrame(routine).to_csv(OUT/"checks"/pool/"daily.csv",index=False)
    print(pool,len(records),flush=True)
    return records


def preview():
    raw = (ROOT/"v115/reconstruction.json").read_bytes()
    assert sha256(raw).hexdigest()=="eb5f2e302c3993344ac2a7345cc9dfa963644a6541cff50508176b2d5e5b8354"
    prior = json.loads(raw)["prior"]
    names = pd.read_csv(Path(__file__).with_name("original105.csv"),dtype=str).set_index("code")
    assert prior["dates"][-1]=="2026-12-25" and prior["codes"][1:]==list(names.index)
    rows = []
    for h in range(1,12):
        ranks = lists(prior["codes"],prior["close"],prior["reference"],h)
        for c in combine(ranks,len(names)):
            rows.append(dict(asof=prior["dates"][-1],lead=h,code=c,name=names.at[c,"name"],label=names.at[c,"label"],
                             dip=ranks["dip"].index(c)+1,jump=ranks["jump"].index(c)+1,
                             focus=c in combine(ranks,10),first=prior["dates"][h-1],last_jump=prior["dates"][h+8],
                             known_dip_days=21-h))
    frame = pd.DataFrame(rows)
    previous = pd.read_csv(ROOT/"v117/priority_20261228.csv",dtype={"code":str})
    for mode in ("dip","jump"):
        assert frame[frame.lead==1].sort_values(mode).code.tolist()==previous[previous["mode"]==mode].code.tolist()
    frame.to_csv(OUT/"conditional.csv",index=False,encoding="utf-8-sig")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(max_workers=5) as pool:
        groups = list(pool.map(run,POOLS))
    table = pd.DataFrame([r for g in groups for r in g])
    assert not table.duplicated(["pool","day","lead","method","k"]).any()
    assert table.groupby("day")["mode"].nunique().eq(1).all() and table.day.nunique()==60
    assert table.query("method=='projected' and mode=='jump'").groupby(["pool","day","k"]).single.nunique().eq(1).all()
    assert (table.query("method=='projected'").equal_hits==table.query("method=='projected'").hits).all()
    table.to_csv(OUT/"events.csv",index=False)
    summary = table.groupby(["pool","method","lead","k","mode"]).agg(events=("day","count"),size=("size","mean"),
        hits=("hits","sum"),all_five=("all_five","sum"),random_hits=("random_hits","sum"),single=("single","sum"),
        single_full=("single_full","sum"),equal_hits=("equal_hits","sum"),equal_all=("equal_all","sum"))
    summary.to_csv(OUT/"summary.csv")
    preview()
    print(summary.loc["original","projected",:,10,:].to_string())
