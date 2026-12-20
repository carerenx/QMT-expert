"""Main-board research, independent VWAP fill model with shared cash and T+1."""
from pathlib import Path
import numpy as np
import pandas as pd
from numba import njit
import main_core as core
from validation_data import A, B, STUDY, listed

POOLS = {"A":A,"B":B,"C":STUDY/"C"/"data","D":STUDY/"D"/"data"}


def market(pool):
    folder = POOLS[pool]
    old_data = core.DATA
    old_stocks = core.STOCKS
    try:
        core.DATA = folder
        core.STOCKS = listed(folder)
        m = core.Market()
    finally:
        core.DATA = old_data
        core.STOCKS = old_stocks
    m.pool = pool
    m.close = m.close.copy()
    m.bars = m.bars[:,:126].copy()
    m.sell_tax = np.where(m.days<"2023-08-28",.001,.0005)
    return m


@njit(cache=True)
def any_outstanding(sizes,targets):
    for j in range(len(sizes)):
        if sizes[j]>0 and j not in targets:
            return True
    return False


@njit(cache=True)
def engine(bars,close,ref,div,split,tax,plan,start,end,minute,capital,rate,extra,delay,adverse,book):
    cash = capital
    sizes = np.zeros(close.shape[1],np.int64)
    count = 0
    nav = np.zeros(end-start)
    last_qty = sizes.copy()
    for i in range(start,end):
        sale = False
        for j in range(1,len(sizes)):
            if sizes[j]==0:
                continue
            cash += sizes[j]*div[i,j]
            sizes[j] = int(sizes[j]*split[i,j]+1e-8)
            if j not in plan[i]:
                sale = True
        last_qty[:] = sizes
        for side in (-1,1):
            if side==-1 and not sale:
                continue
            if side>0 and sale and any_outstanding(sizes,plan[i]):
                continue
            t0 = minute+delay+(2 if side<0 else (22 if sale else 3))
            costs = .00052+extra+(tax[i] if side<0 else 0.)
            slots = max(1,plan.shape[1]-np.count_nonzero(sizes))
            allocation = cash/slots
            for j in range(1,len(sizes)):
                if side<0:
                    if not sizes[j] or j in plan[i]:
                        continue
                elif sizes[j] or last_qty[j] or j not in plan[i]:
                    continue
                wallet = allocation
                for t in range(t0,t0+20):
                    prev = bars[i,t-1,j]
                    bar = bars[i,t,j]
                    if bar[5]<=0 or bar[4]<=0 or prev[4]<=0:
                        continue
                    if bar[1]==bar[2] and abs(bar[3]/ref[i,j]-1)>.045:
                        continue
                    if side>0:
                        limit = np.floor(min(ref[i,j]*1.095,prev[3]*1.01)*100+1e-8)/100
                        qty = int(min(wallet/(1+costs+.0003),(wallet-5)/(1+costs))/limit/100)*100
                        if qty<=0:
                            break
                    else:
                        limit = np.ceil(max(ref[i,j]*.905,prev[3]*.99)*100-1e-8)/100
                        qty = sizes[j]
                    capacity = int(prev[4]*rate)
                    submit = qty if qty<=capacity else capacity//100*100
                    can = int(bar[4]*rate)
                    filled = submit if submit<=can else can//100*100
                    if filled<=0:
                        continue
                    avg = bar[5]/bar[4]
                    if avg>bar[1]+.011 or avg<bar[2]-.011:
                        continue
                    price = min(bar[1],max(bar[2],avg))
                    if adverse:
                        price = bar[1] if side>0 else bar[2]
                    if side*(price-limit)>1e-9:
                        continue
                    value = filled*price
                    fee = max(5.,.0003*value)+costs*value
                    cash -= side*value+fee
                    wallet -= side*value+fee
                    sizes[j] += side*filled
                    assert cash>=-1e-5 and sizes[j]>=0
                    if len(book):
                        assert count<len(book)
                        book[count,0] = i
                        book[count,1] = t
                        book[count,2] = j
                        book[count,3] = side*filled
                        book[count,4] = submit
                        book[count,5] = price
                        book[count,6] = fee
                        book[count,7] = cash
                    count += 1
                    if side<0 and not sizes[j]:
                        break
        nav[i-start] = cash+np.sum(sizes*close[i])
        assert np.count_nonzero(sizes)<=plan.shape[1]
    return nav,count


def replay(m,plan,minute=30,year="2021",until=None,capital=100000.,rate=.02,extra=0.,delay=0,adverse=False,save=None):
    start = m.days.searchsorted(str(year))
    end = m.days.searchsorted(str(until)) if until else len(m.days)
    assert minute+delay+41<m.bars.shape[1] and start>0 and end>start
    assert plan.min()>=-1 and plan.max()<len(m.codes) and not (plan==0).any()
    book = np.empty((len(m.days)*40*plan.shape[1] if save else 0,8))
    nav,count = engine(m.bars,m.close,m.reference,m.div,m.split,m.sell_tax,plan,start,end,minute,capital,rate,extra,delay,adverse,book)
    years = (m.days[end-1]-m.days[start-1]).days/365.25
    path = np.r_[capital,nav]
    result = dict(cagr=(nav[-1]/capital)**(1/years)-1,dd=(path/np.maximum.accumulate(path)-1).min(),fills=count,final=nav[-1])
    if save:
        save.mkdir(parents=True,exist_ok=True)
        trades = pd.DataFrame(book[:count],columns="date minute code qty submit price fee cash".split())
        trades["code"] = np.array(m.codes)[trades.code.astype(int)]
        trades["date"] = m.days[trades.date.astype(int)]
        trades.to_csv(save/"book.csv",index=False)
        pd.Series(nav,index=m.days[start:end]).to_csv(save/"nav.csv",header=["nav"],index_label="day")
        pd.DataFrame(np.array(m.codes+["cash"])[plan[start:end]],index=m.days[start:end]).to_csv(save/"targets.csv",index_label="day")
    return result


@njit(cache=True)
def schedule(sorted_ids,enter,exit_now,life,n):
    plan = np.full((len(enter),n),-1,np.int16)
    expiry = 0
    for i in range(len(enter)):
        if exit_now[i]:
            expiry = 0
            continue
        if i<expiry:
            plan[i] = plan[i-1]
        elif enter[i] and sorted_ids[i,0]>0:
            plan[i] = sorted_ids[i,:n]
            expiry = i+life
    return plan


def leaders(mask,score,n=5):
    score = np.where(mask & np.isfinite(score),score,-np.inf)
    order = np.argsort(-score,axis=1,kind="stable")[:,:n]
    return np.where(np.isfinite(np.take_along_axis(score,order,axis=1)),order,-1).astype(np.int16)


class Signals:
    def __init__(self,m,minute=30):
        self.m = m
        prior = m.adjusted.shift()
        price = m.bars[:,minute,:,3]
        change = price/m.reference
        bounce = price/m.bars[:,1,:,0]
        lag = m.amount.shift().rolling(20).median().to_numpy()
        tradable = (lag>=1e8)&(price>3)&(price<180)&(m.bars[:,minute,:,4]>0)&(np.abs(change-1)<.093)
        tradable[:,0] = False
        self.mask = tradable
        vol = np.log(prior).diff().rolling(20).std().to_numpy()
        self.vol = vol
        self.bounce = bounce
        self.change = change
        self.amount = lag
        self.ret = {p:(prior/prior.shift(p)).to_numpy() for p in (1,2,3,5,10,20,40,60)}
        self.index = {k:v[:,0]*change[:,0]-1 for k,v in self.ret.items()}
        self.index[0] = change[:,0]-1
        self.trend = {k:(prior[0]>prior[0].rolling(k).mean()).to_numpy() for k in (20,60,120,200)}

    def ranks(self):
        r = self.ret
        scores = {"fall":-r[5],"lag":-r[2],"recover":self.bounce**1.5/r[5],
                  "drive":self.bounce,"leader":r[20],"recent":r[5],
                  "swing":self.vol,"pull":r[20]/r[3]**2,"liquid":self.amount,
                  "reverse":1/self.change,"gap":self.bounce/self.change}
        return {name:leaders(self.mask,score) for name,score in scores.items()}

    def gates(self):
        idx = self.index
        gates = {}
        for k,h in [(0,.01),(2,.02),(5,.03),(10,.04)]:
            gates["dip"+str(k)] = idx[k]<-h
            gates["rise"+str(k)] = idx[k]>h
        gates["wash"] = (idx[2]<-.02)|(idx[10]<-.04)
        gates["turn"] = gates["wash"] & (self.bounce[:,0]>1.)
        gates["rush"] = (idx[2]>.02)|(idx[10]>.04)
        gates["trend"] = self.trend[60] & (idx[0]>0)
        return gates


def dual(f,up,recovery,period,life,n):
    idx = f.index
    rebound = ((idx[2]<-.02)|(idx[10]<-.04)) & (f.bounce[:,0]>1+recovery/100)
    gate = (idx[5]>up/100) | rebound
    scores = f.ret[period] if period else np.median([f.ret[k] for k in (10,20,40)],axis=0)
    return schedule(leaders(f.mask,scores),gate,np.zeros(len(gate),bool),life,n)


def compare(folder,iterate):
    folder.mkdir(exist_ok=True,parents=True)
    datasets = []
    for pool in ("A","B"):
        m = market(pool)
        rows = []
        for key,plan in iterate(Signals(m)):
            row = replay(m,plan)
            train = replay(m,plan,until="2024")
            later = replay(m,plan,year="2024")
            rows.append(dict(key=key,train=train["cagr"],later=later["cagr"],**row))
        part = pd.DataFrame(rows).set_index("key")
        part.to_csv(folder/(pool+".csv"))
        datasets.append(part.add_suffix("_"+pool))
        del m
    table = datasets[0].join(datasets[1])
    table["floor"] = table[["cagr_A","cagr_B"]].min(axis=1)
    table["train"] = table[["train_A","train_B"]].min(axis=1)
    table["later"] = table[["later_A","later_B"]].min(axis=1)
    table.to_csv(folder/"grid.csv")
    print(table.nlargest(8,"floor")[["cagr_A","cagr_B","dd_A","dd_B","train","later"]].round(4).to_string())
    print("early",table.nlargest(1,"train").round(4).to_string())
    return table

def smooth(f,window,factor,life,n,minute=30):
    m = f.m
    value = m.bars[:,minute-window+1:minute+1,0,3].mean(axis=1)
    index = value/m.reference[:,0]
    wash = (index*f.ret[2][:,0]<.98)|(index*f.ret[10][:,0]<.96)
    gate = (index*f.ret[5][:,0]>1.02)|(wash & (value>m.bars[:,1,0,0]))
    values = [f.ret[k] for k in (5,10,20)]
    if factor=="mean":
        score = np.mean(values,axis=0)
    elif factor=="median":
        score = np.median(values,axis=0)
    else:
        score = f.ret[int(factor)]
    return schedule(leaders(f.mask,score),gate,np.zeros(len(gate),bool),life,n)


def timing(folder,iterator):
    folder.mkdir(exist_ok=True,parents=True)
    rows = []
    for pool in ("A","B"):
        m = market(pool)
        for minute in (25,29,30,31,35):
            features = Signals(m,minute)
            for key,plan in iterator(features,minute):
                row = replay(m,plan,minute)
                if minute==30:
                    row["late"] = replay(m,plan,year="2024")["cagr"]
                    row["early"] = replay(m,plan,until="2024")["cagr"]
                    row["stress"] = replay(m,plan,rate=.01,delay=3,extra=.001,adverse=True)["cagr"]
                rows.append(dict(pool=pool,key=key,minute=minute,**row))
            del features
        del m
    table = pd.DataFrame(rows)
    table.to_csv(folder/"grid.csv",index=False)
    worst = table.groupby(["key","minute"]).cagr.min().unstack()
    result = table[table.minute==30].groupby("key")[["cagr","dd","late","early","stress"]].min()
    result["neighbors"] = worst.drop(columns=30).median(axis=1)
    result["minimum"] = worst.min(axis=1)
    result["score"] = (result.neighbors+result.cagr)/2
    result = result.sort_values("score",ascending=False)
    result.to_csv(folder/"score.csv")
    print(result.head(10).round(4).to_string())

@njit(cache=True)
def manage(order,trend,recovery,mark,horizon,days,cut):
    plan = np.full((len(trend),3),-1,np.int16)
    until = 0
    entry = 0.
    peak = 0.
    for i in range(len(mark)):
        if i<until:
            peak = max(peak,mark[i])
            stop = (cut>0 and mark[i]<entry*(1-cut/100)) or (cut<0 and mark[i]<peak*(1+cut/100))
            if cut==6:
                stop = mark[i]>entry*1.06
            if stop:
                until = i
            else:
                plan[i] = plan[i-1]
        elif (trend[i] or recovery[i]) and order[i,0]>0:
            until = i+(horizon if trend[i] else days)
            plan[i] = order[i,:3]
            entry = mark[i]
            peak = entry
    return plan


def exit_inputs(f):
    momentum = f.index[5]>.02
    recovery = ((f.index[2]<-.02)|(f.index[10]<-.04)) & (f.bounce[:,0]>1)
    mark = f.m.adjusted[0].shift().to_numpy()*(1+f.index[0])
    return momentum,recovery,mark
