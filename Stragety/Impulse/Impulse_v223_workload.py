# 离线统计 python Stragety/Impulse/Impulse_v223_workload.py。先运行V222。无交易，见V223.md。
# T−11收盘按两榜较好名次核查每侧变动股的三分之一。统计逐日增减与每周首次出现的静态资料量。
# 只复用观察清单。不得跳过每日行情、事件和到期持仓核验。
from datetime import date,timedelta
import pandas as pd
from main_data import ROOT
from selection_core import calendar

OUT = ROOT/"v223"
KEY = ["pair","cap","day","pool"]


def workload(rows):
    previous = set()
    marked = set()
    last_week = None
    last_day = ""
    last_stamp = ""
    for r in rows:
        assert last_stamp<r["asof"]<r["day"] and r["day"]>last_day
        last_day = r["day"]
        last_stamp = r["asof"]
        stamp = date.fromisoformat(last_stamp)
        week = (stamp-timedelta(days=stamp.weekday())).isoformat()
        if last_week!=week:
            marked.clear()
            last_week = week
        current = set(r["codes"])
        assert len(current)==len(r["codes"])
        added = current-previous
        dropped = previous-current
        assert previous-dropped|added==current
        fresh = current-marked
        marked.update(fresh)
        assert current<=marked
        target = set(r["target"])
        hit = target&current
        assert len(hit)==r["hits"] and not ((not r["signal"]) and target)
        yield dict(day=last_day,asof=last_stamp,week=week,early=last_day<"2024-01-01",signal=r["signal"],
                   seen=len(current),new=len(added),drop=len(dropped),first=len(fresh),cumulative=len(marked),
                   watch=" ".join(sorted(current)),append=" ".join(sorted(fresh)),remove=" ".join(sorted(dropped)),
                   hit=len(hit),seats=len(target),miss=len(target-hit),signal_seen=len(current)*int(r["signal"]))
        previous = current


def source():
    base = ROOT/"v222"
    schedule = pd.read_csv(base/"watch.csv",keep_default_na=False)
    events = pd.read_csv(base/"events.csv",keep_default_na=False)
    assert len(schedule)==996*30 and len(events)==43*30
    assert not schedule.duplicated(KEY).any() and not events.duplicated(KEY).any()
    dates = calendar()
    ends = dates[(dates>="2020-12-31")&(dates<="2025-03-03")]
    mapping = dict(zip(ends[11:].strftime("%Y-%m-%d"),ends[:-11].strftime("%Y-%m-%d"),strict=True))
    assert len(mapping)==996 and schedule.day.map(mapping).equals(schedule["asof"])
    joins = KEY+["watch","asof"]
    cols = joins+["hit","seats","miss","seen"]
    joined = schedule.merge(events[cols],on=joins,how="left",validate="one_to_one")
    assert joined.hit.notna().sum()==len(events) and joined.groupby("day").hit.count().isin([0,30]).all()
    return joined


def pair_records(group,logs):
    for day,frame in group.groupby("day",sort=True):
        assert len(frame)==2 and frame["asof"].nunique()==1
        codes = []
        goals = []
        hits = 0
        signal = frame.hit.notna().all()
        for row in frame.itertuples():
            codes.extend(row.watch.split())
            if signal:
                assert row.seen==len(row.watch.split()) and row.hit+len(row.miss.split())==row.seats
                picks = set(logs[row.pool].at[day,"picks"].split())
                kept = picks&set(row.watch.split())
                missed = set(row.miss.split())
                assert len(kept)==row.hit and missed<=picks-kept
                goals.extend(kept|missed)
                hits += len(kept)
        assert len(goals)==len(set(goals))
        yield dict(day=day,asof=frame["asof"].iloc[0],codes=codes,signal=signal,target=goals,hits=hits)


def summarize(table):
    records = []
    for (pair,cap),g in table.groupby(["pair","cap"]):
        assert g.signal.sum()==43 and len(g)==996
        totals = g.groupby("week")["first"].sum()
        assert totals.equals(g.groupby("week").cumulative.max())
        assert g.seen.sum()>0
        records.append(dict(pair=pair,cap=cap,days=len(g),weeks=len(totals),daily=g.seen.sum(),new=g.new.sum(),
                            weekly=totals.sum(),saved=1-totals.sum()/g.seen.sum(),max_day=g.seen.max(),
                            week_mean=totals.mean(),week_max=totals.max(),first_max=g["first"].max(),
                            later_max=g.loc[g.week.duplicated(),"first"].max(),signal_seen=g.signal_seen.sum(),
                            other_seen=g.seen.sum()-g.signal_seen.sum(),hit=g.hit.sum(),seats=g.seats.sum(),
                            missed_days=(g.miss>0).sum(),share=g.hit.sum()/g.seen.sum()))
    return pd.DataFrame(records)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True)
    data = source()
    logs = {}
    for name in data.pool.unique():
        root = ROOT/("v219" if name=="blend" else "v211")
        logs[name] = pd.read_csv(root/name/"strict/minutes.csv",index_col="day",keep_default_na=False)
    parts = []
    for (pair,depth),group in data.groupby(["pair","cap"]):
        parts.append(pd.DataFrame(workload(pair_records(group,logs))).assign(pair=pair,cap=depth))
    output = pd.concat(parts,ignore_index=True)
    output.to_csv(OUT/"daily.csv",index=False)
    by = output.groupby(["pair","cap","early"])[["seen","new","first","signal_seen","hit","seats","miss"]].sum()
    by.to_csv(OUT/"periods.csv")
    report = summarize(output)
    report.to_csv(OUT/"report.csv",index=False)
    print(report[["pair","cap","daily","weekly","saved","signal_seen","hit","share"]].to_string(index=False))
