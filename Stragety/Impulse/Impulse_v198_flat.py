# 离线核查 python Stragety/Impulse/Impulse_v198_flat.py。无实盘入口，见V198.md。
# 原信号按510300十点十日跌超4%优先高波动12日、三日涨超2.5%滞后动量3日，均取五股。
# 急跌先半预算，三日确认后追加。复核V193全池、V195周表、V197逐夜补查，不修改原交易。
# 仅以30个账户都无持仓、目标及应收的收盘确认结清。最后一轮不虚拟卖出。
from concurrent.futures import ProcessPoolExecutor
from math import floor
import numpy as np
import pandas as pd
from capital_core import POOLS
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from omission_core import CASH,load

OUT = ROOT/"v198"
VARIANTS = ("full","week","night")
RULES = ("strict","sell")


def source(pool,rule,variant):
    if variant=="night":
        return ROOT/"v197"/pool/rule
    return ROOT/"v195"/pool/variant/rule


def boundaries():
    common = None
    for pool in POOLS:
        for rule in RULES:
            for variant in VARIANTS:
                frame = pd.read_csv(source(pool,rule,variant)/"daily.csv",index_col="day")
                assert len(frame)==1355 and frame.index.is_unique and frame.index.is_monotonic_increasing
                clear = (frame.targets==0)&(frame.stranded==0)&(frame.due==0)&((frame.cash-frame.nav).abs()<1e-5)
                if common is None:
                    common = clear
                else:
                    assert common.index.equals(clear.index)
                    common &= clear
    assert common.iloc[0] and not common.iloc[-1]
    return common


def labels(pool,variant,dates):
    path = ROOT/("v197" if variant=="night" else "v195")/"targets.csv"
    data = pd.read_csv(path,keep_default_na=False)
    data = data[data.pool==pool]
    if variant!="night":
        data = data[data.variant==variant]
    goals = pd.DataFrame("cash",index=dates,columns=range(5))
    for item in data.itertuples():
        selected = goals.loc[item.day:item.end]
        assert selected.eq("cash").all().all() and len(selected)>0
        goals.loc[item.day:item.end] = [item.picks.split()]*len(selected)
    assert len(data)==60
    return goals,data.day.tolist()


def trace(inputs,folder,goals,common):
    m = inputs.market
    daily = pd.read_csv(folder/"daily.csv",index_col="day")
    fills = pd.read_csv(folder/"fills.csv",dtype={"code":str})
    legs = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    paths,ledger = account_window(m.pool,inputs.cache,inputs.marks,m.days,inputs.grid,folder,goals,CASH)
    assert daily.index.equals(common.index)
    np.testing.assert_allclose(ledger.close,daily.nav,rtol=0,atol=1e-5)
    position = {}
    basis = {}
    for day in daily.index:
        i = m.days.get_loc(day)
        for c,n in position.items():
            position[c] = floor(n*m.split[i,m.codes.index(c)]+1e-8)
        for f in legs.pop(day,[]):
            c = f.code
            old = position.get(c,0)
            if f.qty>0:
                basis[c] = basis.get(c,0.)+f.qty*f.price+f.fee
            else:
                assert old>=-f.qty
                basis[c] *= (old+f.qty)/old
            if old+f.qty:
                position[c] = old+f.qty
            else:
                del position[c]
                del basis[c]
        if common.at[day]:
            assert not position and not basis and goals.loc[day].eq("cash").all()
        value = sum(n*m.close[i,m.codes.index(c)] for c,n in position.items())
        assert abs(daily.at[day,"cash"]+daily.at[day,"due"]+value-daily.at[day,"nav"])<1e-5
    assert not legs
    holdings = []
    for c,n in position.items():
        price = m.close[-1,m.codes.index(c)]
        holdings.append(dict(code=c,qty=n,close=price,value=n*price,cost=basis[c],unrealized=n*price-basis[c]))
    return paths["nav"],daily,fills,holdings


def run(args):
    pool,common = args
    inputs = load(pool,OUT)
    m = inputs.market
    cut = common.index[common][-1]
    count = common.index.get_loc(cut)+1
    ends = common[common & ~common.shift(fill_value=True)].index
    assert common.index[0]=="2021-01-04" and common.index[-1]=="2026-08-06"
    start = m.days[m.days.get_loc(common.index[0])-1]
    years = (pd.Timestamp(cut)-start).days/365.25
    rows = []
    blocks = []
    inventory = []
    for variant in VARIANTS:
        goals,events = labels(pool,variant,common.index)
        assert events==list(inputs.ranking)
        for rule in RULES:
            keys = dict(pool=pool,rule=rule,variant=variant)
            source_dir = source(pool,rule,variant)
            values,daily,fills,holdings = trace(inputs,source_dir,goals,common)
            inventory.extend(dict(**keys,**r) for r in holdings)
            last = common.index[0]
            initial = float(CASH)
            returns = []
            part = []
            for day in ends:
                names = [d for d in events if last<d<=day]
                assert names
                first = names[0]
                final = daily.at[day,"cash"]
                assert common.at[day] and common.at[last]
                begin = common.index.get_loc(last)+1
                end = common.index.get_loc(day)+1
                path = np.r_[initial,values[begin*241:end*241]]
                assert abs(final-path[-1])<1e-5 and abs(initial-daily.at[last,"nav"])<1e-5
                ret = final/initial-1
                part.append(dict(**keys,first=first,end=day,events=len(names),days=end-common.index.get_loc(first),
                                 names=" ".join(names),opening=initial,cash=final,change=final-initial,
                                 gain=ret,minute_dd=drawdown(path)[3]))
                returns.append(ret)
                last = day
                initial = final
            blocks.extend(part)
            assert daily.loc[last:cut,"nav"].sub(initial).abs().max()<1e-5
            assert sum(r["events"] for r in part)==sum(d<=cut for d in events)
            assert abs(CASH*np.prod(1+np.array(returns))-initial)<1e-5
            rest = [d for d in events if d>cut]
            assert len(rest)==1
            tail = np.r_[initial,values[count*241:]]
            total = tail[-1]
            legs = fills[fills.date>cut]
            cost = sum(h["cost"] for h in holdings)
            unrealized = sum(h["unrealized"] for h in holdings)
            assert (legs.qty>0).all() and abs(cost-sum(legs.qty*legs.price+legs.fee))<1e-5
            assert abs(unrealized-total+initial)<1e-5 and daily.loc[cut:,"due"].eq(0).all()
            base = initial/CASH
            winning = sum(r>0 for r in returns)
            rows.append(dict(**keys,cutoff=cut,completed=sum(r["events"] for r in part),blocks=len(part),
                             winning=winning,cash=initial,annual=base**(1/years)-1,
                             closed_dd=drawdown(np.r_[CASH,values[:count*241]])[3],
                             final=total,full_dd=drawdown(np.r_[CASH,values])[3],best=max(returns),worst=min(returns),
                             omit_best=base/(1+max(returns))-1,annual_omit=(base/(1+max(returns)))**(1/years)-1,
                             end2023=daily.loc[:"2023-12-31"].nav.iloc[-1],tail=rest[0],tail_return=total/initial-1,
                             tail_dd=drawdown(tail)[3],tail_low=tail.min()/initial-1,tail_position=cost+unrealized,
                             floating=unrealized,share=unrealized/(total-CASH),tail_fees=legs.fee.sum()))
    return rows,blocks,inventory


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    common = boundaries()
    OUT.mkdir(exist_ok=True,parents=True)
    common.rename("flat").to_csv(OUT/"calendar.csv")
    with ProcessPoolExecutor(max_workers=5) as workers:
        results = list(workers.map(run,[(p,common) for p in POOLS]))
    for k,key in enumerate(("summary","blocks","inventory")):
        frame = pd.DataFrame([r for part in results for r in part[k]])
        if k==0:
            assert len(frame)==30 and not frame.duplicated(["pool","variant","rule"]).any()
            print(frame[frame.pool=="original"][["rule","variant","cutoff","cash","annual","floating","share"]])
        frame.to_csv(OUT/(key+".csv"),index=False)
