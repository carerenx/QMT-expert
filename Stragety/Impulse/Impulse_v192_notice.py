# 离线核验 python Stragety/Impulse/Impulse_v192_notice.py。见V192.md，无交易入口。
# 对原105及四池参考价变化，按周前收盘和前一交易日收盘安排核对，公告日期须严格早于核对日期。
# 不以公告标签自动放行参考价，不修改十点观察、交易或收益路径。
from bisect import bisect_right
from datetime import date,timedelta
from decimal import Decimal
from hashlib import sha256
import re
import pandas as pd

from capital_core import BASE,POOLS
from historical_data import DEST,SOURCES
from main_data import ROOT
from order_guard import guard
from selection_core import calendar

OUT = ROOT/"v192"
HEADER = ["公告日期","分红方案(每10股)","进度","除权除息日","股权登记日","红股上市日","查看详细"]


def events(code,raw):
    page = raw.decode("gb18030","replace")
    rows = [re.sub("<[^>]+>"," ",row).split() for row in re.findall("<tr.*?</tr>",page,re.S)]
    guard(code in page and rows.count(HEADER)==1,"unverified header")
    result = {}
    for r in rows[rows.index(HEADER)+1:]:
        if "实施" not in r or len(r)<7 or not "2021-01-06"<=r[5]<="2026-08-06":
            continue
        guard(r[4]=="实施" and r[5] not in result,"ambiguous action")
        notice = r[0]
        try:
            label = date.fromisoformat(notice)
            if label.isoformat()!=notice or not "2020-01-01"<=notice<=r[6]:
                notice = ""
        except ValueError:
            notice = ""
        split = 1+(Decimal(r[1])+Decimal(r[2]))/10
        result[r[5]] = dict(notice=notice,record=r[6],distribution=Decimal(r[3])/10,ratio=split)
    return result


def read_archive(stocks,dates):
    roots = {}
    for src in SOURCES+[DEST]:
        for c in pd.read_csv(src/"data/audit.csv",dtype={"code":str}).code.tolist()[1:]:
            roots[c] = src/"raw"
    files = []
    result = {}
    for c in sorted(stocks):
        path = roots[c]/(c+".html")
        raw = path.read_bytes()
        index = events(c,raw)
        files.append(dict(code=c,path=path.relative_to(ROOT),summary=sha256(raw).hexdigest(),items=len(index)))
        for day,entry in index.items():
            guard(entry["record"]==dates[dates.index(day)-1],"wrong record date")
            result[c,day] = entry
    pd.DataFrame(files).to_csv(OUT/"files.csv",index=False)
    return result


def timing(dates,day,notice,week):
    i = dates.index(day)
    previous = dates[i-1]
    if not notice:
        return dict(phase="unknown",available_days=None,first_check="",week_early=False,daily_early=False)
    guard("2020-01-01"<=notice<=previous and week<=previous,"invalid timing")
    first = bisect_right(dates,notice)
    count = i-first
    return dict(phase="before" if notice<week else "same_day" if notice==week else "after",
                available_days=count,first_check=dates[first] if count else "",
                week_early=notice<week,daily_early=notice<previous)


def verify(pool,rows,dates,archive):
    weeks = pd.read_csv(ROOT/"v186/weekly.csv",keep_default_na=False)
    weeks = weeks[weeks.pool==pool].set_index("week_start")
    daily = pd.read_csv(ROOT/"v191/daily.csv",keep_default_na=False)
    daily = daily[daily.pool==pool].set_index("day")
    old = pd.read_csv(ROOT/"v191/summary.csv",index_col="pool").loc[pool]
    assert list(daily.index)==dates[dates.index("2021-01-06"):]
    assert not rows.duplicated(["day","code"]).any()
    count = rows.groupby("day").size().reindex(daily.index,fill_value=0)
    assert count.equals(daily.changed)
    flags = count.tolist()
    assert sum(not any(flags[i:i+4]) for i in range(len(flags)-3))==old.windows
    assert len(rows)==old.requests and sum(x>0 for x in flags)==old.days
    members = set(pd.read_csv(BASE/"members.csv",dtype=str)[pool].dropna())
    assert set((r.code,r.day) for r in rows.itertuples() if r.code!="510300")=={k for k in archive if k[0] in members}
    for a in rows.itertuples():
        today = date.fromisoformat(a.day)
        monday = (today-timedelta(days=today.weekday())).isoformat()
        week = weeks.loc[monday]
        cutoff = week["asof"]
        i = dates.index(a.day)
        marker = dates.index(cutoff)
        assert dates[marker]<monday<=dates[marker+1]<=a.day
        if a.code=="510300":
            entry = dict(notice="",record="",distribution=None,ratio=None)
        else:
            entry = archive[a.code,a.day]
            assert abs(float(entry["ratio"])-a.split)<1e-9
            assert abs(float(entry["distribution"])*.8-a.model_dividend)<1e-9
            reference = (a.prior-float(entry["distribution"]))/float(entry["ratio"])
            assert abs(reference-a.reference)<1e-8
        phase = timing(dates,a.day,entry["notice"],cutoff)
        yield dict(pool=pool,code=a.code,day=a.day,stock=a.code!="510300",week_start=monday,cutoff=cutoff,
                   previous=dates[i-1],session=i-marker,holiday_gap=(today-date.fromisoformat(dates[i-1])).days>3,
                   notice=entry["notice"],record=entry["record"],**phase,listed=a.code in week.week.split(),
                   trigger=a.fired,target=a.target,prior_target=a.old_target,strict=a.strict,sell=a.sell,
                   third=daily.at[a.day,"third"],source="retrospective_label")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    dates = calendar().strftime("%Y-%m-%d").tolist()
    stocks = set(pd.read_csv(BASE/"members.csv",dtype=str).stack().dropna())
    assert len(stocks)==400 and dates[0]>="2020-01-01"
    archive = read_archive(stocks,dates)
    actions = pd.read_csv(ROOT/"v191/actions.csv",dtype={"code":str},float_precision="round_trip")
    records = [row for pool in POOLS for row in verify(pool,actions[actions.pool==pool],dates,archive)]
    data = pd.DataFrame(records)
    assert len(data)==len(actions)
    assert not data.duplicated(["pool","day","code"]).any()
    data.to_csv(OUT/"calendar.csv",index=False)
    by_code = data[data.stock].drop_duplicates(["day","code"])
    assert len(by_code)==len(archive)
    summary = data[data.stock].groupby("pool").agg(items=("day","size"),days=("day","nunique"),
                  early=("week_early","sum"),daily=("daily_early","sum"),listed=("listed","sum"),
                  notice_days=("available_days","median"),held=("strict","sum"))
    summary.to_csv(OUT/"summary.csv")
    print(summary.to_string())
    print(pd.crosstab(data.pool,data.phase).to_string())
