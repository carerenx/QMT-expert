# 离线检查：python Stragety/Impulse/Impulse_v86_follow.py。无实盘，见 V86.md。
# 原池外，上一年10点涨超3%且相对强度>1.10的信号，五日超额收缩后与V85等权排名取105。
# V72广度55/35%切换，强市上述信号买最强、强度>0.88续持。弱市3/10日跌超3/5%
# 且早盘增长倍数>0.97选反弹，最多8天。每侧40分钟，参与率5%。
import numpy as np
import pandas as pd
import main_core as core
import main_data as data
from historical_core import START, audit_one, assemble
from historical_data import ROOT, DEST, SOURCES

OUT = ROOT/"v86"


def evaluate(m, start, end):
    pulse = core.Pulse(m)
    values = pulse.intraday(30)
    signal = values[3] & (values[2]>1.03) & (pulse.strength((5,10,20))>1.1)
    mark = m.adjusted.shift().to_numpy()*values[0]
    valid = m.bars[:,30,:,4]>0
    window = slice(start,end-5)
    ret = mark[start+5:end]/mark[window]-1
    excess = ret-ret[:,:1]
    use = signal[window] & valid[start+5:end] & valid[start+5:end,:1] & valid[window,:1]
    assert np.isfinite(excess[use]).all()
    count = use.sum(axis=0)
    total = np.where(use,excess,0).sum(axis=0)
    strong = use & pulse.gates["wide20"][window,None]
    return pd.DataFrame(dict(n=count,score=total/(count+5),total=total,
                             gated=strong.sum(axis=0),gain=np.where(strong,excess,0).sum(axis=0)),
                        index=m.codes).iloc[1:]


def isolate(lists, cache, days, stop, year):
    # Cross strong candidates with the pool defining breadth and weak trades.
    order = list(dict.fromkeys(lists["combined"]+lists["blend"]))
    union = assemble(order,cache,days,stop)
    result = []
    for regime in ("combined","blend"):
        m = assemble(lists[regime],cache,days,stop)
        weak = core.Release(m)
        weak.initialize()
        defense = weak.release(weak.selections(.97,1.5),8,0)
        lookup = np.array([union.codes.index(c) for c in m.codes]+[-1])
        for entry in ("combined","blend"):
            market = assemble(lists[entry],cache,days,stop)
            strong = core.Release(market)
            strong.gates["wide20"] = ~weak.off
            attack = strong.base()
            mapping = np.array([union.codes.index(c) for c in market.codes]+[-1])
            plan = np.full((stop,len(union.codes)+2),-1,dtype=np.int16)
            plan[:,-1] = 30
            plan[:,:-1] = np.where(weak.off,lookup[defense[:,-2]],mapping[attack[:,-2]])[:,None]
            for j,k in enumerate(mapping[:-1]):
                plan[~weak.off,k] = mapping[attack[~weak.off,j]]
            key = regime+"_"+entry
            row = core.execute(union,plan,OUT/key,40,.05,year,"normal")
            file = f"{year}_100000_40_normal_nav.csv"
            if entry==regime:
                assert (OUT/key/file).read_bytes()==(OUT/regime/file).read_bytes()
            row.update(regime=regime,entry=entry,strong_days=int((~weak.off[days.searchsorted(str(year)):]).sum()),
                       ret=row[year])
            result.append(row)
            del strong, market
        del weak, m
    return result


def run():
    OUT.mkdir(exist_ok=True)
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str}).set_index("code")
    ext = scores.loc[~scores.original].sort_index()
    assert len(ext)==173
    sources = {}
    for folder in SOURCES+[DEST]:
        for c in pd.read_csv(folder/"data/audit.csv",dtype={"code":str}).code.iloc[1:]:
            sources[c] = folder/"raw"
    calendar = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    days = calendar[calendar>=START]
    index = data.times(calendar)[-241*len(days):]
    cache = {}
    audit = []
    for c in ["510300",*ext.index]:
        result = audit_one(c,sources.get(c),calendar,index)
        cache[c] = result[0]
        audit.append(result[1])
    checks = pd.DataFrame(audit).set_index("code")
    checks.to_csv(OUT/"audit.csv")
    rows = []
    crossed = []
    for year in range(2022,2027):
        start = days.searchsorted(str(year))
        available = ext.index[checks.loc[ext.index,"days"]>=start]
        stop = min(int(checks.loc[available,"days"].min()),days.searchsorted(str(year+1)))
        assert stop>start+5
        train = assemble(available,cache,days,start)
        f = evaluate(train,days.searchsorted(str(year-1)),start).join(ext[["combined","name"]])
        del train
        base = f.combined.rank(pct=True)
        f["blend"] = (base+f.score.rank(pct=True))/2
        f["frequency"] = (base+f.n.rank(pct=True))/2
        lists = {}
        for key in ["combined","blend","frequency","score"]:
            ordered = f.sort_values([key,"combined"] if key!="combined" else [key],ascending=False,kind="stable")
            lists[key] = ordered.index[:105].tolist()
            f["in_"+key] = f.index.isin(lists[key])
        f.to_csv(OUT/f"selection{year}.csv",index_label="code")
        test = assemble(available,cache,days,stop)
        future = evaluate(test,start,stop)
        del test
        f.join(future.add_prefix("next_")).to_csv(OUT/f"diagnosis{year}.csv",index_label="code")
        for key,codes in lists.items():
            m = assemble(codes,cache,days,stop)
            plan = core.fixed(m)
            for case in ["normal","adverse"]:
                row = core.execute(m,plan,OUT/key,40,.05,year,case)
                row.update(pool=key,last=days[stop-1],sessions=stop-start,
                           overlap=len(set(codes)&set(lists["combined"])))
                rows.append(row)
            del m
        crossed.extend(isolate(lists,cache,days,stop,year))
        print(year,stop-start,flush=True)
    pd.DataFrame(crossed).to_csv(OUT/"crossed.csv",index=False)
    pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)


if __name__=="__main__":
    run()
