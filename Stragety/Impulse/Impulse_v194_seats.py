# 离线归因 python Stragety/Impulse/Impulse_v194_seats.py。不产生订单，见V194.md。
# 10点十日跌超4%高波动五股12天优先，三日涨超2.5%滞后动量五股3天。急跌半预算三日确认再追加。
# 仅复核周前五日双榜各前10并集覆盖的V193实际模拟持仓、成交及扣费损益，不重排或改动成交。
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import floor
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import CASH,load
from priority_core import rankings

OUT = ROOT/"v194"
METHODS = ("week","control","base","update","expand")


def seats(m,signals,rule):
    rows = {}
    amounts = m.amount.to_numpy()
    for day,event in signals.items():
        i = m.days.get_loc(day)
        prior = dict(close=m.close[i-20:i],reference=m.reference[i-20:i],turnover=amounts[i-20:i])
        order = rankings(dict(codes=m.codes,**prior))[event.mode]
        for rank,c in enumerate(event.picks.split(),1):
            flags = {name:c in getattr(event,name+"_miss").split() for name in METHODS}
            rows[day,c] = dict(pool=m.pool,rule=rule,day=day,mode=event.mode,code=c,rank=rank,
                               raw_rank=order.index(c)+1,lead=event.lead,carried=0,qty=0,buy=0.,sell=0.,
                               fees=0.,dividend=0.,start=0.,end=0.,last="",held_end=False,pnl=0.,**flags)
    assert len(rows)==300 and sum(r["week"] for r in rows.values())==300-sum(x.week for x in signals.values())
    return rows


def attribute(m,signals,rule):
    base = ROOT/"v193"/m.pool/rule
    daily = pd.read_csv(base/"daily.csv",index_col="day")
    minutes = pd.read_csv(base/"minutes.csv",index_col="day",keep_default_na=False)
    trades = pd.read_csv(base/"fills.csv",dtype={"code":str})
    legs = defaultdict(list)
    for r in trades.itertuples():
        legs[r.date].append(r)
    assert len(daily)==1353 and daily.index.equals(minutes.index)
    assert list(signals)==minutes.index[((minutes["mode"]=="jump")&(minutes.left==2))|
                                        ((minutes["mode"]=="dip")&(minutes.left==11))].tolist()
    rows = seats(m,signals,rule)
    pos = {}
    owner = {}
    due = defaultdict(float)
    cash = float(CASH)
    equity = cash
    for day,record in daily.iterrows():
        i = m.days.get_loc(day)
        if day in signals:
            event = signals[day]
            assert event.picks==minutes.at[day,"picks"] and event.mode==minutes.at[day,"mode"]
            for c in event.picks.split():
                if c in pos:
                    opening = pos[c]*m.close[i-1,m.codes.index(c)]
                    rows[owner[c],c]["end"] = opening
                    rows[day,c].update(start=opening,carried=pos[c])
                owner[c] = day
        changes = defaultdict(float)
        for c,n in pos.items():
            j = m.codes.index(c)
            value = n*m.div[i,j]
            changes[c] += value-n*m.close[i-1,j]
            due[i+5] += value
            rows[owner[c],c]["dividend"] += value
            pos[c] = floor(n*m.split[i,j]+1e-8)
        cash += due.pop(i,0.)
        for leg in legs.pop(day,[]):
            c = leg.code
            seat = rows[owner[c],c]
            gross = leg.qty*leg.price
            if leg.qty>0:
                assert c in minutes.at[day,"picks"].split()
                seat["buy"] += gross
                seat["qty"] += leg.qty
            else:
                seat["sell"] -= gross
            seat["fees"] += leg.fee
            pos[c] = pos.get(c,0)+leg.qty
            assert pos[c]>=0
            if not pos[c]:
                del pos[c]
            cash -= gross+leg.fee
            changes[c] -= gross+leg.fee
        for c,n in pos.items():
            changes[c] += n*m.close[i,m.codes.index(c)]
        for c,value in changes.items():
            seat = rows[owner[c],c]
            seat["pnl"] += value
            seat["last"] = day
        assert abs(cash-record.cash)<1e-5 and abs(sum(due.values())-record.due)<1e-5
        assert abs(equity+sum(changes.values())-record.nav)<1e-5
        equity = record.nav
    for c,n in pos.items():
        rows[owner[c],c].update(held_end=True,end=n*m.close[-1,m.codes.index(c)])
    df = pd.DataFrame(rows.values())
    assert not legs and abs(df.pnl.sum()+CASH-equity)<1e-5
    assert (df.sell+df.end+df.dividend-df.start-df.buy-df.fees-df.pnl).abs().max()<1e-5
    assert abs(df.fees.sum()-trades.fee.sum())<1e-6
    assert abs(df.buy.sum()+df.sell.sum()-(trades.qty.abs()*trades.price).sum())<1e-5
    return df


def run(pool):
    inputs = load(pool,OUT)
    source = pd.read_csv(ROOT/"v186/events.csv",keep_default_na=False)
    events = {e.day:e for e in source[source.pool==pool].itertuples()}
    assert len(events)==60 and list(events)==list(inputs.ranking)
    assert all(events[day].picks.split()==v[:5] for day,v in inputs.ranking.items())
    return pd.concat([attribute(inputs.market,events,r) for r in ("strict","sell")],ignore_index=True)


def summarize(table):
    for (pool,rule),g in table.groupby(["pool","rule"]):
        for part,sub in (("all",g),("early",g[g.day<"2024"]),("late",g[g.day>="2024"]),
                         ("dip",g[g["mode"]=="dip"]),("jump",g[g["mode"]=="jump"])):
            for method in METHODS:
                missed = sub[sub[method]]
                yield dict(pool=pool,rule=rule,part=part,method=method,seats=len(sub),miss=len(missed),
                           bought=int((missed.qty>0).sum()),carried=int((missed.carried>0).sum()),
                           used=int(((missed.qty>0)|(missed.carried>0)).sum()),buy=missed.buy.sum(),
                           buy_share=missed.buy.sum()/sub.buy.sum(),fees=missed.fees.sum(),
                           wins=missed.pnl.clip(lower=0).sum(),losses=missed.pnl.clip(upper=0).sum(),
                           net=missed.pnl.sum(),total=sub.pnl.sum(),absolute=missed.pnl.abs().sum()/sub.pnl.abs().sum())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        table = pd.concat(workers.map(run,POOLS),ignore_index=True)
    assert len(table)==3000 and not table.duplicated(["pool","rule","day","code"]).any()
    table.to_csv(OUT/"seats.csv",index=False)
    summary = pd.DataFrame(summarize(table))
    summary.to_csv(OUT/"summary.csv",index=False)
    print(summary.query("method=='week' and part=='all'")[["pool","rule","miss","bought","carried","net","total"]])

    # Each weekly omission here is a complete isolated position. Recheck from the raw executions.
    for (pool,rule),part in table[table.week].groupby(["pool","rule"]):
        fills = pd.read_csv(ROOT/"v193"/pool/rule/"fills.csv",dtype={"code":str})
        for r in part.itertuples():
            assert not r.start and not r.end and not r.dividend and r.day<=r.last
            chosen = fills[(fills.code==r.code)&(fills.date>=r.day)&(fills.date<=r.last)]
            assert chosen.qty.sum()==0 and chosen.qty.clip(lower=0).sum()==r.qty
            assert abs(sum(chosen.qty*chosen.price+chosen.fee)+r.pnl)<1e-5
