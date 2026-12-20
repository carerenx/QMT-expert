"""Frozen development universe market timing and diversified portfolio scores."""
import numpy as np
import pandas as pd
from numba import njit
from regime_core import market, STUDY, MarketSignals, leaders, schedule, replay, sweep
from portfolio_core import POOLS

DEST = STUDY.parent/"v79"
for label in ("E","F"):
    POOLS[label] = STUDY/label/"data"


def signals(m,minute):
    prior = m.adjusted.shift()
    ratio = m.bars[:,minute,:,3]/m.reference
    bounce = m.bars[:,minute,:,3]/m.bars[:,1,:,0]
    use = (m.amount.shift().rolling(20).median().to_numpy()>5e7)&(m.bars[:,minute,:,4]>0)
    use[:,0] = False
    df = pd.DataFrame(index=m.days)
    for k in (0,1,2,4,9,19):
        multiple = (prior/prior.shift(k)).to_numpy()*ratio
        df[f"med{k}"] = pd.DataFrame(multiple).where(use).median(axis=1).to_numpy()-1
        df[f"idx{k}"] = multiple[:,0]-1
    df["advance"] = pd.DataFrame(ratio>1).where(use).mean(axis=1).to_numpy()
    df["intraday"] = pd.DataFrame(bounce).where(use).median(axis=1).to_numpy()-1
    df["etf"] = bounce[:,0]-1
    df["prev"] = prior[0].pct_change(fill_method=None).to_numpy()
    return df


def make_signals():
    DEST.mkdir(exist_ok=True,parents=True)
    collection = {}
    for pool in "ABCD":
        m = market(pool)
        for minute in (25,29,30,31,35,60):
            collection.setdefault(minute,[]).append(signals(m,minute))
        del m
    for minute,frames in collection.items():
        frame = sum(frames)/len(frames)
        frame.to_csv(DEST/f"market{minute}.csv",index_label="date")


def read(f):
    df = pd.read_csv(DEST/f"market{f.minute}.csv",index_col=0,parse_dates=True)
    assert df.index.equals(f.m.days)
    return df


def baskets(f,n=10):
    eligible = f.mask & (f.m.bars[:,f.minute,:,3]<(900/n))
    beta = f.beta
    scores = {"liquid":f.amount,"beta":beta,"high":f.vol,"low":-f.vol,
              "return":f.ret[20]/f.ret[10],"bounce":f.bounce,"loser":-f.ret[5]}
    return {name:leaders(eligible,score,n) for name,score in scores.items()}


def conditions(d):
    result = {}
    for field in ("med","idx"):
        for k,h in [(0,.01),(2,.02),(4,.03),(9,.04)]:
            result[f"up{field}{k}"] = d[field+str(k)]>h
            result[f"down{field}{k}"] = d[field+str(k)]<-h
    result["breadth"] = d.advance>.8
    result["panic"] = d.advance<.2
    result["wash"] = ((d.med2<-.03)|(d.med9<-.05)) & (d.intraday>0)
    result["jump"] = (d.med0>.01)&(d.intraday>.01)
    return result


def baseline(f):
    d = read(f)
    groups = baskets(f)
    for mode,trigger in conditions(d).items():
        for name,order in groups.items():
            for life in (3,6,10):
                yield f"{mode}_{name}_{life}",schedule(order,trigger.to_numpy(),f.off,life,8)

@njit(cache=True)
def sequence(signals,orders,lives,n):
    output = np.full((signals.shape[1],n),-1,np.int16)
    end = 0
    for i in range(len(output)):
        if i<end:
            output[i] = output[i-1]
            continue
        for j in range(len(lives)):
            if signals[j,i] and orders[j,i,0]>0:
                output[i] = orders[j,i,:n]
                end = i+lives[j]
                break
    return output


def basic_gates(d,mode):
    drop = d.idx9<-.04
    if mode=="both":
        drop |= d.idx4<-.03
    if mode=="short":
        drop = d.idx4<-.03
    surge = d.advance>.80
    rally = d.idx2>.02
    return np.stack([drop,surge,rally])


def layers(groups,style):
    names = {"same":["high"]*3,"beta":["beta"]*3,"leader":["high","high","return"],
             "dip":["high","loser","high"],"mix":["beta","loser","return"],
             "change":["high","loser","return"]}[style]
    return np.stack([groups[k] for k in names])


def horizon(d,groups,down,life,up,short):
    flags = np.stack([d.idx9<-down/100,d.idx2>up/100])
    orders = np.stack([groups["high"],groups["return"]])
    return sequence(flags,orders,np.array([life,short]),5)
