# 离线检查：python Stragety/Impulse/Impulse_v88_dynamic.py。无实盘，见 V88.md。
# 外部股昨收后按量能、同行强度、趋势、距高点、大涨次数等权取105。另测加入10点成交额。
# 追加对照：昨收分前四分之一、全外部同日信号按昨收分或10点分择优。
# V85外部固定池广度55/35%切换，弱市3/10日跌超3/5%选早盘增长倍数>0.97反弹股最多8日。
# 强市10点涨超3%、相对强度>1.10选最强，强度>0.88续持。每侧40分钟，参与率5%。
import numpy as np
import pandas as pd
import main_core as core
import main_data as data
from historical_core import START, audit_one, assemble
from historical_data import ROOT, DEST, SOURCES

OUT = ROOT/"v88"


def features(m, industry):
    prior = m.adjusted.shift().iloc[:,1:]
    amount = m.amount.shift().iloc[:,1:]
    growth = prior/prior.shift(20)
    groups = industry.loc[m.codes[1:]].fillna(-1).to_numpy()
    peers = growth.T.groupby(groups).transform("median").T
    early = pd.DataFrame(m.bars[:,:31,:,5].sum(axis=1)).iloc[:,1:]
    factors = {}
    factors["volume"] = amount.rolling(5).mean()/amount.rolling(20).mean()
    factors["sector"] = growth-peers
    factors["sector"].iloc[:,groups==-1] = np.nan
    factors["trend"] = prior/prior.rolling(60).mean()
    factors["near"] = prior/prior.rolling(60).max()
    factors["surge"] = (prior/prior.shift()>=1.05).astype(float).rolling(20).sum()
    factors["early"] = early/early.shift().rolling(20).median()
    ranks = {k:v.replace([np.inf,-np.inf],np.nan).rank(pct=True,axis=1).fillna(.5) for k,v in factors.items()}
    ranks["prior"] = sum(ranks[k] for k in ("volume","sector","trend","near","surge"))/5
    ranks["live10"] = (5*ranks["prior"]+ranks["early"])/6
    return ranks


def signals(m, gate, start, industry, label):
    study = core.Pulse(m)
    raw = study.strength((5,10,20))
    v = study.intraday(30)
    ok = v[3] & (v[2]>1.03) & (raw>1.10) & gate[:,None]
    factors = features(m,industry)
    mark = m.adjusted.shift().to_numpy()*v[0]
    active = m.bars[:,30,:,4]>0
    order = factors["prior"].copy()
    order.columns = m.codes[1:]
    positions = order.sort_index(axis=1).rank(axis=1,ascending=False,method="first")[m.codes[1:]]
    events = []
    for i,j in zip(*np.where(ok)):
        if i<start:
            continue
        row = dict(day=m.days[i],code=m.codes[j],pool=label,strength=raw[i,j])
        for k,values in factors.items():
            row[k] = values.iat[i,j-1]
        row["size"] = len(m.codes)-1
        for lag in (1,5,10,20):
            row["rank"+str(lag)] = positions.iat[i-lag+1,j-1]
        for h in (1,5,10):
            if i+h<len(gate) and active[i+h,j] and active[i,0] and active[i+h,0]:
                row["ex"+str(h)] = mark[i+h,j]/mark[i,j]-mark[i+h,0]/mark[i,0]
        events.append(row)
    return events,study,raw,ok,factors


def trial(year,available,original,cache,days,stop,industry):
    start = days.searchsorted(str(year))
    base = pd.read_csv(ROOT/f"v87/lists{year}.csv",dtype=str).B.tolist()
    assert not set(available)&set(original) and set(base)<=set(available)
    b = assemble(base,cache,days,stop)
    weak = core.Release(b)
    weak.initialize()
    gate = ~weak.off
    fixed = weak.release(weak.selections(.97,1.5),8,0)
    del weak,b
    o = assemble(original,cache,days,stop)
    events = signals(o,gate,start,industry,"original")[0]
    del o
    codes = base+sorted(set(available)-set(base))
    m = assemble(codes,cache,days,stop)
    result = signals(m,gate,start,industry,"external")
    events.extend(result[0])
    study = result[1]
    raw = result[2]
    ok = result[3]
    ranks = result[4]
    keep = study.mask & (raw>.88) & gate[:,None]
    rows = []
    masks = {"base":np.broadcast_to(np.arange(len(m.codes))<=105,ok.shape),"all":np.ones_like(ok)}
    for key in ("prior","live10"):
        frame = ranks[key].copy()
        frame.columns = codes
        picked = frame.sort_index(axis=1).rank(axis=1,ascending=False,method="first")[codes]<=105
        assert picked.sum(axis=1).eq(105).all()
        masks[key] = np.column_stack([np.zeros(stop,dtype=bool),picked.to_numpy()])
        names = np.array(codes)
        pd.DataFrame([names[r] for r in picked.to_numpy()[start:]],index=m.days[start:]).to_csv(
            OUT/f"{key}{year}.csv",index_label="day")
    order = ranks["prior"].copy()
    order.columns = codes
    quarter = order.sort_index(axis=1).rank(axis=1,ascending=False,method="first")[codes]<=len(codes)//4
    masks["quarter"] = np.column_stack([np.zeros(stop,dtype=bool),quarter.to_numpy()])
    masks["rank_prior"] = masks["all"]
    masks["rank_live10"] = masks["all"]
    for key,mask in masks.items():
        choice = raw
        if key.startswith("rank_"):
            choice = np.column_stack([np.zeros(stop),ranks[key[5:]].to_numpy()])
        scores = np.where(ok & mask,choice,-1)
        plan = core.rotate(scores,keep,gate,30,None)
        plan[~gate,:-1] = fixed[~gate,-2,None]
        if key=="base":
            assert np.array_equal(plan[:,list(range(106))+[-2]],fixed[:,:-1])
        for case in ("normal","adverse"):
            row = core.execute(m,plan,OUT/key,40,.05,year,case)
            if key=="base":
                for suffix in (".csv","_nav.csv"):
                    file = f"{year}_100000_40_{case}"+suffix
                    assert (OUT/key/file).read_bytes()==(ROOT/"v87/BBBB"/file).read_bytes()
            row.update(pool=key,ret=row[year],last=days[stop-1],sessions=stop-start,
                       signals=int((ok & mask)[start:].sum()),size=len(codes))
            rows.append(row)
    return rows,events


def run():
    OUT.mkdir(exist_ok=True)
    raw = pd.read_csv(ROOT/"v64/data/audit.csv",dtype={"code":str})
    original = raw.loc[raw.accepted,"code"].tolist()[1:]
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str}).set_index("code")
    ext = scores.loc[~scores.original].sort_index()
    industry = pd.read_csv(ROOT/"v85/features.csv",dtype={"code":str}).set_index("code").industry
    assert len(ext)==173 and len(original)==105
    sources = {}
    for folder in SOURCES+[DEST]:
        for c in pd.read_csv(folder/"data/audit.csv",dtype={"code":str}).code.iloc[1:]:
            sources[c] = folder/"raw"
    calendar = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    days = calendar[calendar>=START]
    index = data.times(calendar)[-241*len(days):]
    cache = {}
    audit = []
    for c in ["510300",*original,*ext.index]:
        result = audit_one(c,sources.get(c),calendar,index)
        cache[c] = result[0]
        audit.append(result[1])
    checks = pd.DataFrame(audit).set_index("code")
    checks.to_csv(OUT/"audit.csv")
    rows = []
    events = []
    for year in range(2021,2027):
        start = days.searchsorted(str(year))
        available = ext.index[checks.loc[ext.index,"days"]>=start]
        stop = min(int(checks.loc[available,"days"].min()),days.searchsorted(str(year+1)))
        assert stop>start+10
        result = trial(year,available,original,cache,days,stop,industry)
        rows.extend(result[0])
        events.extend(result[1])
        pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
        pd.DataFrame(events).to_csv(OUT/"events.csv",index=False)
        print(year,len(events),flush=True)


if __name__=="__main__":
    run()
