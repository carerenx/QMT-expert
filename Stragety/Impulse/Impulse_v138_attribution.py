# 离线归因 python Stragety/Impulse/Impulse_v138_attribution.py。无实盘入口，见 V138.md。
# 原V137账本，V81十日跌超4%优先高波动五股12日，三日涨超2.5%滞后动量五股3日。
# 10点有量、3至90元、涨跌绝对值低于9.3%，前20日成交额中位至少1亿元。
# 成交后按实际持仓计盈亏，跨目标续持归首次建仓信号，按峰值到谷底逐股合计损益。
from math import floor,log,log1p
import numpy as np
import pandas as pd
from breadth_core import market
from main_data import ROOT
from validation_core import check_lock
from event_core import schedule

OUT = ROOT/"v138"


def episode(nav):
    values = np.r_[30000.,nav.to_numpy()]
    high = np.maximum.accumulate(values)
    drop = values/high-1
    trough = int(np.argmin(drop))
    if trough==0:
        raise ValueError("no drawdown")
    peak = int(np.flatnonzero(values[:trough]==high[trough])[-1])
    after = np.flatnonzero(values[trough+1:]>=high[trough])
    recovery = int(trough+1+after[0]) if len(after) else None
    return dict(dd=drop[trough],peak_nav=values[peak],peak=nav.index[peak-1] if peak else "initial",
                trough=nav.index[trough-1],decline=trough-peak,
                recovered=nav.index[recovery-1] if recovery else "open",
                underwater=recovery-peak if recovery else len(nav)-peak,
                start=peak,end=trough)


def contributions(m,daily,fills,labels):
    assert daily.index.tolist()==list(labels)
    idx = {c:j for j,c in enumerate(m.codes)}
    trades = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    position = {}
    owner = {}
    prior = 30000.
    rows = []
    for offset,d in enumerate(daily.index):
        i = m.days.get_loc(d)
        plan = labels[d]
        today = trades.pop(d,[])
        names = set(position)|{a.code for a in today}
        steps = {}
        for c in sorted(names):
            j = idx[c]
            qty = position.get(c,0)
            before = qty*m.close[i-1,j]
            rights = qty*m.div[i,j]
            position[c] = floor(qty*m.split[i,j]+1e-8)
            if c not in owner:
                assert c in plan["targets"] and plan["event"]
                owner[c] = (plan["event"],plan["mode"])
            steps[c] = dict(event=owner[c][0],branch=owner[c][1],opening=before,
                            dividend=rights,flow=0.,fee=0.,exiting=c not in plan["targets"],
                            residual=bool(offset and qty and c not in labels[daily.index[offset-1]]["targets"]))
        for a in today:
            c = a.code
            position[c] += a.qty
            assert position[c]>=0
            steps[c]["flow"] -= a.qty*a.price
            steps[c]["fee"] += a.fee
        nav = daily.nav.iloc[offset]
        delta = nav-prior
        factor = log1p(delta/prior)/delta if delta else 1/prior
        pnl = 0.
        for c,s in steps.items():
            value = position[c]*m.close[i,idx[c]]
            gain = value-s["opening"]+s["dividend"]+s["flow"]-s["fee"]
            pnl += gain
            rows.append(dict(day=d,code=c,ending=value,pnl=gain,logpart=gain*factor,**s))
            if not position[c]:
                del position[c]
                del owner[c]
        assert abs(delta-pnl)<1e-5, (d,pnl,delta)
        assert len(set(position)-set(plan["targets"]))==daily.stranded.iloc[offset]
        assert abs(sum(n*m.close[i,idx[c]] for c,n in position.items())+
                   daily.cash.iloc[offset]+daily.due.iloc[offset]-nav)<1e-5
        prior = nav
    assert not trades
    table = pd.DataFrame(rows)
    assert abs(table.logpart.sum()-log(prior/30000.))<1e-8
    assert abs(table.pnl.sum()-(prior-30000.))<1e-5
    return table


def inspect(m,x,labels):
    source = ROOT/"v137"/x.flat_rule/str(x.window)/x.pool/x.key
    daily = pd.read_csv(source/"daily.csv",index_col="day")
    fills = pd.read_csv(source/"fills.csv",dtype={"code":str})
    t = contributions(m,daily,fills,labels)
    path = OUT/x.flat_rule/str(x.window)/x.pool/x.key
    path.mkdir(parents=True,exist_ok=True)
    stats = episode(daily.nav)
    assert abs(stats["dd"]-x.dd)<1e-9 and abs(sum(t.fee)-x.fees)<1e-5
    period = daily.index[stats.pop("start"):stats.pop("end")]
    t["in_dd"] = t.day.isin(period)
    t.to_csv(path/"holdings.csv",index=False)
    lost = t[t.in_dd]
    high = stats["peak_nav"]
    assert abs(lost.pnl.sum()/high-x.dd)<1e-8
    by_code = lost.groupby("code").pnl.sum().sort_values()
    negative = by_code[by_code<0]
    by_event = lost.groupby(["event","branch"]).pnl.sum().sort_values()
    stock = t.groupby("code").agg(dict(pnl="sum",fee="sum",logpart="sum")).sort_values("logpart",ascending=False)
    event = t.groupby(["event","branch"]).agg(dict(pnl="sum",fee="sum",logpart="sum")).sort_values("logpart",ascending=False)
    stock["drawdown"] = by_code/high
    event["drawdown"] = by_event/high
    stock.to_csv(path/"stock.csv")
    event.to_csv(path/"event.csv")
    total = stock.logpart.sum()
    stats.update(pool=x.pool,key=x.key,rule=x.flat_rule,window=x.window,cagr=x.cagr,log_return=total,
                 dip=lost.loc[lost.branch=="dip","pnl"].sum()/high,
                 jump=lost.loc[lost.branch=="jump","pnl"].sum()/high,
                 residual=lost.loc[lost.residual,"pnl"].sum()/high,
                 exit_day=lost.loc[lost.exiting,"pnl"].sum()/high,fees=lost.fee.sum()/high,
                 n_losing=len(negative),worst=negative.index[0],worst_loss=negative.iloc[0]/high,
                 first3_share=negative.head(3).sum()/negative.sum(),worst_event=by_event.index[0][0],
                 worst_event_loss=by_event.iloc[0]/high,leader=stock.index[0],top_log=stock.logpart.iloc[0],
                 top5_log=stock.logpart.head(5).sum(),best_event=event.index[0][0],
                 best_event_log=event.logpart.iloc[0],names=len(stock),
                 dip_log=t.loc[t.branch=="dip","logpart"].sum(),jump_log=t.loc[t.branch=="jump","logpart"].sum())
    assert abs(stats["dip"]+stats["jump"]-x.dd)<1e-8
    return stats


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    paths = pd.read_csv(ROOT/"v137/results.csv")
    assert len(paths)==48 and not paths.duplicated(["pool","key","flat_rule","window"]).any()
    rows = []
    for label in "ADBCEF":
        m = market(label)
        labels = schedule(m)
        for x in paths[paths.pool==label].itertuples():
            rows.append(inspect(m,x,labels))
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        print(label,len(rows),flush=True)
