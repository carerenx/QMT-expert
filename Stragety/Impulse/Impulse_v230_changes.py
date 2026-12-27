# 离线压力核验 python Stragety/Impulse/Impulse_v230_changes.py。无实盘入口，前置V211、219、222，见V230.md。
# 保留两池共有股，T−11独有股两榜较好名次优先取三分之一。首轮无法提前排表，用全池。
# 10点510300十日跌超4%优先，按20日波动选五只12日，先半仓确认后追加。三日涨超2.5%按滞后动量选5只3日。
# 20日成交额中位至少1亿，有量，价格3至90元，绝对涨跌低于9.3%。普通新买25%上限，纯退出最多60分钟。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from change_limit_core import HERE,names,plan,reference,watchlists
from formation_window_core import checked_market,FIRST,LAST
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from paper_session_core import generate

OUT = ROOT/"v230"
CASH = 50000


def compare(tables,source,first):
    for name,frame in tables.items():
        other = pd.read_csv(source/(name+".csv"),dtype={"code":str},parse_dates=[] if name=="daily" else ["date"])
        def before(df):
            date = "day" if name=="daily" else "date"
            return df.loc[df[date]<first].reset_index(drop=True) if first else df
        pd.testing.assert_frame_equal(before(frame),before(other),check_dtype=False,rtol=0,atol=1e-7)


def stats(dest,inputs,tables,counts,targets):
    m,cache,marks,grid = inputs
    daily = tables["daily"].set_index("day")
    assert daily.index[0]==FIRST and daily.index[-1]==LAST
    arrays,ledger = account_window(m.pool,cache,marks,m.days,grid,dest,targets,CASH)
    np.testing.assert_allclose(ledger.close,daily.nav,rtol=0,atol=1e-6)
    nav = np.r_[CASH,arrays["nav"]]
    np.testing.assert_allclose(nav[241::241],daily.nav,rtol=0,atol=1e-6)
    for day in ("2024-09-12","2024-10-18",LAST):
        at = daily.loc[day]
        assert at.targets==at.stranded==at.due==0 and at.nav==at.cash
    end = daily.at[LAST,"cash"]
    pivot = daily.loc[:"2023-12-31","nav"].iloc[-1]
    start = daily.at["2024-09-12","cash"]
    finish = daily.at["2024-10-18","cash"]
    years = (pd.Timestamp(LAST)-pd.Timestamp("2020-12-31")).days/365.25
    return dict(cash=end,annual=(end/CASH)**(1/years)-1,dd=drawdown(nav)[3],early=pivot/CASH-1,recent=end/pivot-1,
                sept=finish/start-1,sept_net=finish-start,fees=counts.fees.sum(),orders=counts.orders.sum(),
                fills=counts.fills.sum(),missing=daily.missing.sum(),stranded=daily.stranded.sum())


def run(pool):
    groups = names()
    root = OUT/pool
    root.mkdir(exist_ok=True,parents=True)
    inputs = checked_market(pool,OUT,sorted(groups[pool]))
    m = inputs[0]
    scopes = watchlists(m,groups)
    logs = {rule:pd.read_csv(reference(pool,rule)/"minutes.csv",index_col="day",keep_default_na=False)
            for rule in ("strict","sell")}
    cols = ["mode","picks","left"]
    pd.testing.assert_frame_equal(logs["strict"][cols],logs["sell"][cols])
    results = []
    changes = []
    for pair,scope in {"full":{},**scopes}.items():
        schedule,targets,events = plan(m,logs["strict"],pair,scope)
        lost = [row for row in events if row["lost"]]
        first = lost[0]["day"] if lost else None
        assert bool(lost)==(pair!="full")
        changes.extend(lost)
        for rule,log in logs.items():
            dest = root/pair/rule
            dest.mkdir(exist_ok=True,parents=True)
            with TemporaryDirectory(dir=dest) as tmp:
                tables,counts = generate(Path(tmp)/"account.db",m,schedule,"limited",capital=CASH,flat_rule=rule,
                                         verified_listings=True,formation_window=True)
            assert tables["daily"].iloc[:2].cash.eq(CASH).all() and counts.iloc[:2].orders.eq(0).all()
            tables["daily"] = tables["daily"].iloc[2:].reset_index(drop=True)
            counts = counts.iloc[2:].set_index("day")
            for field in ("decide","positive","exposure"):
                pd.testing.assert_series_equal(log[field],counts[field],check_dtype=False)
            compare(tables,reference(pool,rule),first)
            for name,frame in tables.items():
                frame.to_csv(dest/(name+".csv"),index=False)
            counts.assign(picks=[" ".join(schedule[day]["targets"]) for day in counts.index]).to_csv(dest/"minutes.csv")
            row = stats(dest,inputs,tables,counts,targets)
            results.append(dict(pool=pool,pair=pair,rule=rule,**row))
            print(pool,pair,rule,round(row["cash"],2),flush=True)
    return results,changes


def summarize(frames):
    changes = pd.DataFrame([e for _,events in frames for e in events])
    keys = ["day","asof","pair","pool","mode"]
    ref = pd.read_csv(HERE/"V222_misses.csv",dtype=str).rename(columns={"miss":"lost"})
    pd.testing.assert_frame_equal(changes.set_index(keys)[["lost"]].sort_index(),ref.set_index(keys).sort_index())
    changes.to_csv(OUT/"changes.csv",index=False)
    table = pd.DataFrame([r for records,_ in frames for r in records])
    table.to_csv(OUT/"all.csv",index=False)
    original = table[table.pair=="full"].drop(columns="pair").set_index(["pool","rule"])
    base = table[table.pair!="full"].set_index(["pool","rule"])
    assert len(base)==16 and len(original)==10 and original.index.is_unique
    results = base[["pair"]].copy()
    for column in original:
        results[column] = base[column].to_numpy()-original.loc[base.index,column].to_numpy()
    results.to_csv(OUT/"diff.csv")
    print(results[["pair","cash","dd","sept"]].to_string())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        summarize(list(workers.map(run,names())))
