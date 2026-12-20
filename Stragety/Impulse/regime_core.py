"""Market-wide timing and cross-sectional controls."""
import numpy as np
import pandas as pd
from portfolio_core import Signals, leaders, market, STUDY, replay, schedule, exit_inputs


class MarketSignals(Signals):
    def __init__(self,m,minute=30):
        super().__init__(m,minute)
        self.minute = minute
        history = np.log(m.adjusted.shift()).diff()
        self.beta = history.rolling(60).cov(history[0]).div(history[0].rolling(60).var(),axis=0).to_numpy()
        self.corr = history.rolling(60).corr(history[0]).to_numpy()
        self.liquid = pd.DataFrame(self.amount).where(self.mask).rank(axis=1,pct=True).to_numpy()
        self.off = np.zeros(len(m.days),bool)
        self.scores = {"beta":self.beta,"corr":self.corr,"size":self.amount,
                       "quiet":-self.vol,"volatile":self.vol,"drive":self.bounce,
                       "drop":-self.ret[5],"recover":self.bounce/self.ret[5],
                       "leader":self.ret[10],"pull":self.ret[20]/self.ret[3]**2,
                       "gap":self.bounce/self.change,"dip":-self.change,
                       "recent":self.ret[3],"resilient":self.ret[20]/self.ret[10]}

    def variants(self):
        signals = exit_inputs(self)
        for factor,score in self.scores.items():
            for cutoff in (0,.5,.8):
                ids = leaders(self.mask & (self.liquid>cutoff),score)
                for gate,entry in [("bull",signals[0]),("bear",signals[1]),("dual",signals[0]|signals[1])]:
                    for life in (5,8,12):
                        yield f"{gate}_{life}_{factor}_{cutoff}",schedule(ids,entry,self.off,life,3)


def sweep(version,generate,minutes=(30,),pools=("A","B","C")):
    folder = STUDY.parent/version
    folder.mkdir(exist_ok=True,parents=True)
    results = []
    for pool in pools:
        m = market(pool)
        rows = []
        for minute in minutes:
            f = MarketSignals(m,minute)
            for key,plan in generate(f):
                row = replay(m,plan,minute)
                rows.append(dict(pool=pool,minute=minute,key=key,**row))
            del f
        part = pd.DataFrame(rows)
        part.to_csv(folder/(pool+".csv"),index=False)
        print(pool,part.nlargest(2,"cagr")[["key","cagr","dd"]].round(4).to_string(),flush=True)
        results.extend(rows)
        del m
    frame = pd.DataFrame(results)
    narrow = frame[frame.minute==30]
    table = narrow.pivot(index="key",columns="pool",values="cagr")
    table["floor"] = table.min(axis=1)
    table["worst_dd"] = narrow.groupby("key").dd.min()
    table["score"] = table.floor
    if len(minutes)>1:
        alt = frame[frame.minute!=30].groupby(["key","minute"]).cagr.min().unstack()
        table["neighbors"] = alt.median(axis=1)
        table["minimum"] = alt.min(axis=1)
        table["score"] = (table.floor+table.neighbors)/2
    table = table.sort_values("score",ascending=False)
    table.to_csv(folder/"grid.csv")
    print(table.head(12).round(4).to_string(),flush=True)
    return table

from numba import njit


@njit(cache=True)
def two_leg(hot,cold,momentum,repair,life,days,n):
    plan = np.full((len(hot),n),-1,np.int16)
    until = 0
    for i in range(len(hot)):
        if i<until:
            plan[i] = plan[i-1]
        elif momentum[i] and hot[i,0]>0:
            plan[i] = hot[i,:n]
            until = i+life
        elif repair[i] and cold[i,0]>0:
            plan[i] = cold[i,:n]
            until = i+days
    return plan


def registry(f):
    result = {}
    for name in ("recent","beta","gap","resilient","size","drive","volatile"):
        low = {"beta":.5,"gap":.8,"drive":.5,"volatile":.8}.get(name,0.)
        result[name] = leaders(f.mask & (f.liquid>low),f.scores[name])
    return result
