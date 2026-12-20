# 离线检查：python Stragety/Impulse/Impulse_v89_path.py。无实盘，见 V89.md。
# V87外部B广度55/35%切换，弱市3/10日跌超3/5%选早盘倍数>0.97反弹股最多8日。
# 强市10点涨超3%且强度>1.10选最强，>0.88续持。分别测试排名上升、按升幅选股，
# 或开仓后第1/2/3/5日10点跑输510300时退出。每侧40分钟，参与率5%。
import numpy as np
import pandas as pd
import main_core as core
import main_data as data
from historical_core import START, audit_one, assemble
from historical_data import ROOT, DEST, SOURCES

OUT = ROOT/"v89"


def account(m,plan,gate,mark,year,label,rule,case):
    folder = OUT/label/rule
    folder.mkdir(parents=True,exist_ok=True)
    lag = int(rule[-1]) if rule.startswith("exit") else 0
    active = -1
    entered = -1
    exits = []
    def decide(i,held,target):
        nonlocal active,entered
        if active!=held:
            active = held
            entered = i-1
        if (held>=0 and lag and i-entered==lag and gate[entered] and gate[i]
                and target==held and m.bars[i,30,held,4]>0 and m.bars[i,30,0,4]>0):
            excess = mark[i,held]/mark[entered,held]-mark[i,0]/mark[entered,0]
            if excess<0:
                exits.append((m.days[i],m.codes[held],excess))
                return -1
        return target
    row = core.replay(m,plan,year,100000,40,case,folder,execution="directional",on_target=decide)
    core.verify(m,next(pd.DataFrame([row]).itertuples()),folder,execution="directional")
    stem = f"{year}_100000_40_{case}"
    if rule=="base":
        ref = ROOT/("v87/BBOB" if label=="original" else "v88/all")
        for suffix in [".csv","_nav.csv"]:
            assert (folder/(stem+suffix)).read_bytes()==(ref/(stem+suffix)).read_bytes()
    row.update(pool=label,rule=rule,ret=row[year],last=m.days[-1],signals=len(exits))
    return row,[dict(year=year,pool=label,rule=rule,scenario=case,date=x[0],code=x[1],excess=x[2]) for x in exits]


def paths(m,gate,year,label,mark):
    file = OUT/label/"base"/f"{year}_100000_40_normal.csv"
    book = pd.read_csv(file,dtype={"code":str},parse_dates=["date"])
    position = 0
    records = []
    for i in range(m.days.searchsorted(str(year)),len(gate)):
        if position:
            trade["income"] += position*m.div[i,j]
            position = int(position*m.split[i,j]+1e-8)
        for x in book[book.date==m.days[i]].itertuples():
            if not position:
                assert x.qty>0
                j = m.codes.index(x.code)
                first = i
                trade = dict(pool=label,year=year,code=x.code,day=x.date,strong=bool(gate[i]),
                             cost=0.,income=0.,closed=False)
                records.append(trade)
            assert x.code==m.codes[j]
            position += x.qty
            assert position>=0
            if x.qty>0:
                trade["cost"] += x.qty*x.price+x.fee
            else:
                trade["income"] += -x.qty*x.price-x.fee
            if not position:
                trade.update(closed=True,end=x.date,days=i-first,net=trade["income"]/trade["cost"]-1)
                for h in (1,2,3,5):
                    if i-first>=h and m.bars[first+h,30,j,4]>0 and m.bars[first+h,30,0,4]>0:
                        trade["ex"+str(h)] = mark[first+h,j]/mark[first,j]-mark[first+h,0]/mark[first,0]
    final = 100000+sum(t["income"]-t["cost"] for t in records)
    if position:
        final += position*m.close[-1,j]
    nav = pd.read_csv(file.with_name(file.stem+"_nav.csv")).nav
    assert abs(final-nav.iloc[-1])<.001
    return records


def test(year,base,group,label,cache,days,stop,fixed,gate,events):
    codes = list(dict.fromkeys(group+base))
    m = assemble(codes,cache,days,stop)
    pulse = core.Pulse(m)
    raw = pulse.strength((5,10,20))
    values = pulse.intraday(30)
    eligible = np.arange(len(m.codes))<=len(group)
    ok = values[3] & (values[2]>1.03) & (raw>1.1) & gate[:,None] & eligible
    keep = pulse.mask & (raw>.88) & gate[:,None] & eligible
    mark = m.adjusted.shift().to_numpy()*values[0]
    start = days.searchsorted(str(year))
    lift = np.full(raw.shape,np.nan)
    matrix = np.array([0]+[m.codes.index(c) for c in base]+[-1])
    for x in events.itertuples():
        i = days.get_loc(x.day)
        j = m.codes.index(x.code)
        assert ok[i,j] and start<=i<stop
        lift[i,j] = (x.rank5-x.rank1)/x.size
    assert np.array_equal(ok[start:],np.isfinite(lift[start:]))
    rows = []
    triggers = []
    for rule in ("base","rising","fastest","exit1","exit2","exit3","exit5"):
        mask = ok & (lift>0) if rule=="rising" else ok
        score = 2+lift if rule=="fastest" else raw
        plan = core.rotate(np.where(mask,score,-1),keep,gate,30,None)
        plan[~gate,:-1] = matrix[fixed[~gate,-2,None]]
        for case in ("normal","adverse"):
            a = account(m,plan,gate,mark,year,label,rule,case)
            rows.append(a[0])
            triggers.extend(a[1])
    outcomes = []
    for x in events.itertuples():
        i = days.get_loc(x.day)
        j = m.codes.index(x.code)
        row = x._asdict()
        row.pop("Index")
        row["lift"] = lift[i,j]
        for h in (1,2,3,5,10):
            if i+h<stop and m.bars[i+h,30,j,4]>0 and m.bars[i+h,30,0,4]>0 and m.bars[i,30,0,4]>0:
                row["ex"+str(h)] = mark[i+h,j]/mark[i,j]-mark[i+h,0]/mark[i,0]
        if "ex10" in row:
            for h in (1,2,3,5):
                if "ex"+str(h) in row:
                    row["forward"+str(h)] = mark[i+10,j]/mark[i+h,j]-mark[i+10,0]/mark[i+h,0]
        outcomes.append(row)
    return rows,triggers,paths(m,gate,year,label,mark),outcomes


def run():
    OUT.mkdir(exist_ok=True)
    columns = ["day","pool","code","size","rank1","rank5","rank10","rank20"]
    signals = pd.read_csv(ROOT/"v88/events.csv",usecols=columns,dtype={"code":str},parse_dates=["day"])
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str}).set_index("code")
    ext = scores.loc[~scores.original].sort_index()
    original = pd.read_csv(ROOT/"v87/lists2021.csv",dtype=str).O.tolist()
    assert len(ext)==173 and not set(original)&set(ext.index)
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
    tables = {k:[] for k in ("results","triggers","positions","events")}
    for year in range(2021,2027):
        start = days.searchsorted(str(year))
        available = ext.index[checks.loc[ext.index,"days"]>=start]
        stop = min(int(checks.loc[available,"days"].min()),days.searchsorted(str(year+1)))
        assert stop>start+10
        base = pd.read_csv(ROOT/f"v87/lists{year}.csv",dtype=str).B.tolist()
        external = base+sorted(set(available)-set(base))
        b = assemble(base,cache,days,stop)
        weak = core.Release(b)
        weak.initialize()
        gate = ~weak.off
        fixed = weak.release(weak.selections(.97,1.5),8,0)
        del weak,b
        for label,group in [("original",original),("external",external)]:
            events = signals[(signals.day.dt.year==year)&(signals.pool==label)]
            values = test(year,base,group,label,cache,days,stop,fixed,gate,events)
            for name,rows in zip(tables,values):
                tables[name].extend(rows)
        for name,rows in tables.items():
            pd.DataFrame(rows).to_csv(OUT/(name+".csv"),index=False)
        print(year,len(tables["results"]),flush=True)


if __name__=="__main__":
    run()
