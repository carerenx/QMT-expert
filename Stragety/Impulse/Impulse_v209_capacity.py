# 离线诊断 python Stragety/Impulse/Impulse_v209_capacity.py。无交易入口，见V209.md。
# 全池在前夜以最近20日10:08与10:11的较小量估计1%参与能否覆盖万元整手需求。
# 少于10天达标则提示复核。与全日量均摊和成交额排序比较。仅事后核查V205首次入场目标，不换股。
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import load

OUT = ROOT/"v209"


def score(close,minute,average,amount):
    assert len(close)>0 and np.isfinite(close).all() and (close>0).all()
    assert all(x.shape==(20,len(close)) and np.isfinite(x).all() and x.min()>=0
               for x in (minute,average,amount))
    lots = np.maximum(1,np.floor(100/close+1e-9)).astype(int)
    need = lots*10000
    values = dict(need=need,amount=np.median(amount,axis=0))
    for name,data in (("clock",minute),("daily",average)):
        days = (data>=need).sum(axis=0)
        values[name] = days
        values[name+"_ratio"] = np.median(data/need,axis=0)
        values[name+"_flag"] = days<10
    return values


def nightly(m,marks):
    codes = m.codes[1:]
    shares = m.bars[:,:,1:,4]
    assert shares.shape==(len(m.days),115,len(codes)) and np.isfinite(shares).all() and shares.min()>=0
    minute = np.minimum(shares[:,38],shares[:,41])
    total = np.stack([marks[c]["full_volume"] for c in codes],axis=1)
    assert total.shape==minute.shape and (total>=shares.sum(axis=1)).all()
    average = total/240
    amount = m.amount.to_numpy()[:,1:]
    dates = m.days.strftime("%Y-%m-%d")
    first = m.days.get_loc("2021-01-06")
    assert first>=20 and dates[0]>="2020-01-01"
    data = []
    for i in range(first,len(dates)):
        past = slice(i-20,i)
        values = score(m.close[i-1,1:],minute[past],average[past],amount[past])
        data.append(values)
    frame = pd.DataFrame({k:np.concatenate([r[k] for r in data]) for k in data[0]})
    frame["pool"] = m.pool
    frame["day"] = np.repeat(dates[first:],len(codes))
    frame["asof"] = np.repeat(dates[first-1:-1],len(codes))
    frame["code"] = np.tile(codes,len(dates)-first)
    assert len(frame)==1353*len(codes) and (frame["asof"]<frame.day).all()
    return frame,minute[first:].ravel()


def prioritize(subset):
    subset = subset.copy()
    assert subset.groupby(["pool","day"]).size().eq(5).all()
    for name in ("clock","daily","amount"):
        cols = [name,"code"] if name=="amount" else [name,name+"_ratio","code"]
        top = subset.sort_values(cols).groupby(["pool","day"]).head(1)
        subset[name+"_first"] = subset.index.isin(top.index)
    return subset


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    grid = inputs.grid[2:]
    for t,stamp in ((38,"10:08"),(41,"10:11")):
        assert (pd.DatetimeIndex(grid[:,t]).strftime("%H:%M")==stamp).all()
    data,realized = nightly(m,inputs.marks)
    data.to_csv(OUT/(pool+"_prior.csv"),index=False)
    data["small"] = realized<data.need
    data["realized"] = realized
    all_days = list(inputs.ranking)
    all_names = data[data.day.isin(all_days)].copy()
    assert len(all_names)==60*(len(m.codes)-1)
    sample = pd.read_csv(ROOT/"v205/batches.csv",dtype={"code":str})
    sample = sample[(sample.pool==pool)&(sample.rule=="strict")]
    subset = sample.merge(data,on=["pool","day","code"],how="left",validate="one_to_one")
    assert subset.notna().all().all() and set(subset.day)<=set(all_days)
    subset["zero"] = subset.both_fill==0
    subset["lost"] = subset.zero&(subset.base_fill>0)
    return all_names,prioritize(subset)


def summarize(df):
    rows = []
    for pool,group in df.groupby("pool"):
        for key in ("small","zero","lost"):
            for label in ("clock_flag","daily_flag","clock_first","daily_first","amount_first"):
                yes = group[key]
                flag = group[label]
                rows.append(dict(pool=pool,label=key,rule=label,n=len(group),actual=yes.sum(),alerts=flag.sum(),
                                 hit=(yes&flag).sum(),miss=(yes&~flag).sum(),false_alarm=(~yes&flag).sum()))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        results = list(workers.map(run,POOLS))
    market = pd.concat([a for a,b in results],ignore_index=True)
    signals = pd.concat([b for a,b in results],ignore_index=True)
    assert len(signals)==1350 and market.groupby("pool").day.nunique().eq(60).all()
    assert market.day.nunique()==60
    market.to_csv(OUT/"all_names.csv",index=False)
    signals.to_csv(OUT/"selected.csv",index=False)
    stats = summarize(signals)
    stats.to_csv(OUT/"summary.csv",index=False)
    print(stats[stats.label=="small"].to_string(index=False))
