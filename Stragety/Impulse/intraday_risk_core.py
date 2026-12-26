"""Economic holdings at minute closes. Pure mark-to-market utilities, see V153.md."""
from collections import defaultdict
from math import floor
import numpy as np
import pandas as pd

CAPITAL = 30000.


def mark_day(opening,liquid,receivable,prices,volume_flags,fills):
    """Change ownership and cash at execution, not notification. Never sell a T+0 buy."""
    cash = np.full(241,liquid,dtype=float)
    codes = set(opening)|{item.code for item in fills}
    assert codes==set(prices)==set(volume_flags)
    balances = {c:np.full(241,opening.get(c,0),dtype=int) for c in codes}
    same_day = {c:np.zeros(241,dtype=int) for c in codes}
    prior = -1
    for item in fills:
        t = item.minute
        assert 0<=t<241 and prior<=t and item.detail==t+2
        prior = t
        c = item.code
        assert volume_flags[c][t] and item.qty!=0 and item.price>0 and item.fee>=0
        cash[t:] -= item.qty*item.price+item.fee
        balances[c][t:] += item.qty
        if item.qty>0:
            same_day[c][t:] += item.qty
        assert balances[c][t]>=same_day[c][t] and cash[t]>=-1e-5
    nav = cash+receivable
    frozen = np.zeros(241)
    quiet = np.zeros(241)
    peak_weight = np.zeros(241)
    end = {}
    for c in sorted(codes):
        price = prices[c]
        assert price.shape==(241,) and np.isfinite(price).all() and price.min()>0
        holding = balances[c]*price
        nav += holding
        frozen += same_day[c]*price
        quiet += holding*(~volume_flags[c])
        peak_weight = np.maximum(peak_weight,holding)
        if balances[c][-1]:
            end[c] = int(balances[c][-1])
    assert np.isfinite(nav).all() and nav.min()>0
    arrays = dict(nav=nav,cash=cash,overnight=nav-cash-receivable-frozen,new=frozen,
                  no_volume=quiet,largest=peak_weight)
    return end,arrays


def drawdown(values):
    assert values.ndim==1 and len(values)>1 and np.all(np.isfinite(values)) and np.all(values>0)
    depth = 1-values/np.maximum.accumulate(values)
    trough = int(depth.argmax())
    peak = int(values[:trough+1].argmax())
    after = np.flatnonzero(values[trough+1:]>=values[peak])
    recovery = trough+1+int(after[0]) if len(after) else None
    return peak,trough,recovery,float(depth[trough])


def account(name,cache,marks,days,grid,base,key):
    source = base/"strict/10"/name/key
    targets = pd.read_csv(base/(name+"_targets.csv"),index_col=0,dtype=str)
    assert len(targets)==1355 and targets.index.tolist()==days[days.year>=2021].strftime("%Y-%m-%d").tolist()
    return account_window(name,cache,marks,days,grid,source,targets,CAPITAL)


def account_window(name,cache,marks,days,grid,source,targets,capital):
    daily = pd.read_csv(source/"daily.csv",index_col="day")
    trades = pd.read_csv(source/"fills.csv",dtype={"code":str})
    legs = {d:list(g.itertuples()) for d,g in trades.groupby("date")}
    assert capital>0 and daily.index.equals(targets.index)
    assert daily.index.tolist()==days[(days>=daily.index[0])&(days<=daily.index[-1])].strftime("%Y-%m-%d").tolist()
    assert grid.shape==(len(daily),241)
    assert pd.DatetimeIndex(grid[:,0]).strftime("%Y-%m-%d").tolist()==daily.index.tolist()
    pos = {}
    due = defaultdict(float)
    cash = float(capital)
    equity = float(capital)
    paths = []
    checks = []
    for k,info in enumerate(daily.itertuples()):
        day = info.Index
        i = days.get_loc(day)
        goals = set(targets.loc[day])-{"cash"}
        assert len(goals)==info.targets
        for code,n in pos.items():
            due[i+5] += n*cache[code]["div"][i]
            pos[code] = floor(n*cache[code]["split"][i]+1e-8)
        cash += due.pop(i,0.)
        unpaid = sum(due.values())
        executions = legs.pop(day,[])
        codes = set(pos)|{x.code for x in executions}
        prices = {c:marks[c]["price"][i] for c in codes}
        volumes = {c:marks[c]["traded"][i] for c in codes}
        pos,path = mark_day(pos,cash,unpaid,prices,volumes,executions)
        paths.append(path)
        nav = path["nav"]
        cash = float(path["cash"][-1])
        assert abs(cash-info.cash)<1e-5 and abs(nav[-1]-info.nav)<1e-5
        assert abs(unpaid-info.due)<1e-5
        assert len(goals-set(pos))==info.missing and len(set(pos)-goals)==info.stranded
        t = int(nav.argmin())
        checks.append(dict(pool=name,day=day,prior=equity,low_time=pd.Timestamp(grid[k,t]),
                           low=nav[t],close=nav[-1],low_return=nav[t]/equity-1,close_return=nav[-1]/equity-1,
                           overnight=path["overnight"][t],new=path["new"][t],no_volume=path["no_volume"][t],
                           largest=path["largest"][t],cash=path["cash"][t],due=unpaid))
        equity = nav[-1]
    assert not legs
    arrays = {key:np.concatenate([p[key] for p in paths]) for key in paths[0]}
    df = pd.DataFrame(checks)
    return arrays,df


def measure(name,arrays,df,grid):
    values = np.r_[CAPITAL,arrays["nav"]]
    closes = np.r_[CAPITAL,df.close.to_numpy()]
    np.testing.assert_allclose(values[241::241],closes[1:],rtol=0,atol=1e-6)
    peak,trough,recovery,depth = drawdown(values)
    close_depth = drawdown(closes)[3]
    assert depth>=close_depth-1e-10 and trough>0
    clock = grid.ravel()
    def stamp(k):
        if k is None:
            return "unrecovered"
        return str(pd.Timestamp(clock[k-1])) if k else "start"
    idx = trough-1
    worst = df.loc[df.low_return.idxmin()]
    stats = dict(pool=name,close_dd=close_depth,minute_dd=depth,extra=depth-close_depth,
                 peak=stamp(peak),trough=stamp(trough),recovery=stamp(recovery),
                 peak_value=values[peak],trough_value=values[trough],worst=worst.low_return,
                 worst_minute=worst.low_time,worst_close=worst.close_return,
                 days5=int((df.low_return<-.05).sum()),close5=int((df.close_return<-.05).sum()),
                 hidden=int(((df.low_return<-.05)&(df.close_return>=-.05)).sum()),
                 worst_new=worst["new"]/worst.low,worst_old=worst.overnight/worst.low,
                 worst_quiet=worst.no_volume/worst.low,worst_largest=worst.largest/worst.low,
                 final=df.close.iloc[-1])
    for key in ("overnight","new","no_volume","largest"):
        stats["trough_"+key] = arrays[key][idx]/values[trough]
    assert stats["days5"]==stats["hidden"]+stats["close5"]
    return stats
