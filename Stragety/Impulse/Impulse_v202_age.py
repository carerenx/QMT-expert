# 离线回放 python Stragety/Impulse/Impulse_v202_age.py。无实盘入口，见V202.md。
# 十点510300十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。价格3至90元、
# 有量、绝对涨跌低于9.3%、20日成交额中位至少1亿元。急跌先半预算，三日确认后第四日追加。
# 普通新买限25%，纯退出最多60分钟。保持V193撮合和上市日约束，比较t−2及t−3取价。
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from capital_core import POOLS
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,load
from paired_replay_core import simulate

OUT = ROOT/"v202"
CUT = "2026-07-28"
FIRST = "2021-01-06"


def periods(days):
    assert days[0]==FIRST and days[-1]=="2026-08-06" and len(days)==1353
    yield "closed",FIRST,CUT
    yield "recent","2024",CUT
    yield "full",FIRST,days[-1]
    for year in range(2021,2027):
        yield str(year),str(year),min(CUT,str(year)+"-12-31")


def measure(inputs,rule,age):
    m = inputs.market
    base = ROOT/"v193"/m.pool/rule
    folder = OUT/m.pool/rule/str(age)
    folder.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=folder) as tmp:
        result = simulate(Path(tmp)/"account.db",m,rule,FIRST,quote_age=age)
    for k,frame in result.items():
        f = k+".csv"
        frame.to_csv(folder/f,index=False)
        if age==2:
            assert (folder/f).read_bytes()==(base/f).read_bytes(),(m.pool,rule,k)
    signals = ["day","mode","left","picks","positive","decide","refill","exposure"]
    log = result["minutes"]
    old = pd.read_csv(base/"minutes.csv",keep_default_na=False)
    pd.testing.assert_frame_equal(log[signals],old[signals],check_dtype=False,rtol=0,atol=1e-10)
    daily = result["daily"].set_index("day")
    goals = inputs.experiment[0].iloc[2:].copy()
    goals.index = goals.index.strftime("%Y-%m-%d")
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,inputs.grid[2:],folder,goals,CASH)
    nav = np.r_[CASH,arrays["nav"]]
    np.testing.assert_allclose(nav[241::241],daily.nav,rtol=0,atol=1e-6)
    np.testing.assert_allclose(ledger.close,daily.nav,rtol=0,atol=1e-6)
    fills = result["fills"].copy()
    fills["date"] = fills.date.dt.strftime("%Y-%m-%d")
    rows = []
    for period,start,end in periods(daily.index):
        df = daily.loc[start:end]
        a = daily.index.get_loc(df.index[0])
        b = daily.index.get_loc(df.index[-1])+1
        path = nav[241*a:241*b+1]
        last = df.iloc[-1]
        stamp = daily.index[a-1] if a else "2020-12-31"
        years = (pd.Timestamp(df.index[-1])-pd.Timestamp(stamp)).days/365.25
        legs = fills[fills.date.isin(df.index)]
        batches = log[log.day.isin(df.index)]
        value = last.nav-last.cash-last.due
        flat = last.targets==last.stranded==last.due==0 and abs(value)<1e-5
        gross = (legs.qty.abs()*legs.price).sum()
        rows.append(dict(pool=m.pool,rule=rule,age=age,period=period,day=df.index[-1],flat=flat,
                         start=path[0],end=path[-1],cash=last.cash,due=last.due,market=value,
                         gain=path[-1]/path[0]-1,annual=(path[-1]/path[0])**(1/years)-1,
                         minute_dd=drawdown(path)[3],orders=batches.orders.sum(),fills=len(legs),
                         fees=legs.fee.sum(),turnover=gross/df.nav.mean(),gross=gross,
                         missing=df.missing.sum(),stranded=df.stranded.sum(),skipped=df.skipped.sum()))
    print(m.pool,rule,age,rows[0],flush=True)
    return rows


def run(pool):
    inputs = load(pool,OUT)
    return [r for rule in ("strict","sell") for age in (2,3) for r in measure(inputs,rule,age)]


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.DataFrame([r for batch in workers.map(run,POOLS) for r in batch])
    assert len(table)==180 and not table.duplicated(["pool","rule","age","period"]).any()
    table.to_csv(OUT/"risk.csv",index=False)
