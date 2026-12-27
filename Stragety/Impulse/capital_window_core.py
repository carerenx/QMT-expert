"""Cash starts at original new signals. Historical paired evidence only. See V213.md."""
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd

from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from paired_replay_core import simulate

POOLS = ("original","turn7")
RULES = ("strict","sell")
CAPITALS = (30000,50000,100000)
CUT = "2026-07-28"
END = "2026-08-06"
FIRST = "2021-01-06"


def windows(days,new_signals):
    assert days.is_monotonic_increasing and days.is_unique and str(days[-1].date())==END
    assert len(new_signals)==60 and sorted(set(new_signals))==list(new_signals)
    assert list(new_signals)[0]==FIRST
    yield "continuous",FIRST,END
    for year in range(2021,2027):
        start = next(day for day in new_signals if day.startswith(str(year)))
        last = CUT if year==2026 else str(days[days.year==year][-1].date())
        assert start<=last
        yield str(year),start,last


def folder(out,pool,rule,cash,period):
    return out/str(cash)/pool/rule/period


def replay(inputs,out,rule,cash,period,first,end):
    m = inputs.market
    dest = folder(out,m.pool,rule,cash,period)
    dest.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=dest) as tmp:
        frames = simulate(Path(tmp)/"account.db",m,rule,first,capital=cash,through=end)
    for key,frame in frames.items():
        name = key+".csv"
        frame.to_csv(dest/name,index=False)
        if cash==50000 and period=="continuous":
            assert (dest/name).read_bytes()==(ROOT/"v193"/m.pool/rule/name).read_bytes(),(m.pool,rule,key)
    return measure(inputs,dest,rule,cash,period,first,end)


def measure(inputs,dest,rule,cash,period,first,end):
    m = inputs.market
    daily = pd.read_csv(dest/"daily.csv",index_col="day")
    log = pd.read_csv(dest/"minutes.csv",keep_default_na=False,index_col="day")
    assert daily.index[0]==first and daily.index[-1]==end and daily.index.equals(log.index)
    base = pd.read_csv(ROOT/"v193"/m.pool/rule/"minutes.csv",keep_default_na=False,index_col="day")
    cols = ["mode","left","picks","positive","decide","exposure"]
    pd.testing.assert_frame_equal(log[cols],base.loc[first:end,cols])
    assert (log.iloc[0]["mode"],log.iloc[0].left) in (("dip",11),("jump",2))
    plans = inputs.experiment[0]
    begin = plans.index.get_loc(first)
    stop = plans.index.get_loc(end)+1
    goals = plans.iloc[begin:stop].copy()
    goals.index = goals.index.strftime("%Y-%m-%d")
    assert goals.index.equals(log.index)
    assert [" ".join(c for c in row if c!="cash") for row in goals.values]==log.picks.tolist()
    grid = inputs.grid[begin:stop]
    arrays,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,grid,dest,goals,cash)
    values = np.r_[float(cash),arrays["nav"]]
    np.testing.assert_allclose(values[241::241],daily.nav,rtol=0,atol=1e-6)
    np.testing.assert_allclose(ledger.close,daily.nav,rtol=0,atol=1e-6)
    rows = []
    stops = [(period,end)]
    if period=="continuous":
        stops.append(("closed",CUT))
    for label,last in stops:
        n = daily.index.get_loc(last)+1
        section = daily.iloc[:n]
        book = log.iloc[:n]
        path = values[:241*n+1]
        peak,low,recovered,dd = drawdown(path)
        flat = section.iloc[-1]
        value = flat.nav-flat.cash-flat.due
        settled = flat.targets==flat.stranded==flat.due==0 and abs(value)<1e-5
        stamps = grid.ravel()
        def stamp(j):
            return str(pd.Timestamp(stamps[j-1])) if j else "initial"
        fresh = ((book["mode"]=="jump")&(book.left==2))|((book["mode"]=="dip")&(book.left==11))
        annual = None
        if label in ("closed","continuous"):
            years = (pd.Timestamp(last)-pd.Timestamp("2020-12-31")).days/365.25
            annual = (path[-1]/cash)**(1/years)-1
        rows.append(dict(pool=m.pool,rule=rule,capital=cash,period=label,first=first,last=last,
                         gain=path[-1]/cash-1,annual=annual,minute_dd=dd,peak=stamp(peak),low=stamp(low),
                         recovered=stamp(recovered) if recovered is not None else "unrecovered",
                         nav=path[-1],cash=flat.cash,due=flat.due,market=value,settled=settled,
                         new=fresh.sum(),complete=(section.loc[fresh,"missing"]==0).sum(),
                         missing=section.missing.sum(),stranded=section.stranded.sum(),blocked=section.blocked.sum(),
                         orders=book.orders.sum(),fills=book.fills.sum(),fees=book.fees.sum()))
    return rows


def compare(table):
    keys = ["rule","capital","period","first","last"]
    parts = [table[table.pool==name].set_index(keys).sort_index() for name in POOLS]
    a,b = parts
    assert a.index.is_unique and a.index.equals(b.index) and a.new.equals(b.new)
    cols = ["gain","minute_dd","missing","complete","fees","stranded"]
    pairs = (b[cols]-a[cols]).add_prefix("change_")
    pairs["both_settled"] = a.settled&b.settled
    pairs["both_improve"] = (pairs.change_gain>0)&(pairs.change_minute_dd<0)
    return pairs.reset_index()
