# 离线检查：python Stragety/Impulse/Impulse_v90_confirm.py。无实盘，见 V90.md。
# 固定B广度55/35%切换，弱市3/10日跌超3/5%反弹最多8天，强市10点涨超3%且强度>1.10选最强，>0.88续持。
# 强市新仓第2至5日落后510300，分别叠加强度连降、放量下跌、行业下跌且排名退步或三取二退出。40分钟5%。
import numpy as np
import pandas as pd
import main_core as core
from historical_core import assemble
from historical_data import ROOT
from path_windows import windows

OUT = ROOT/"v90"


def conditions(m,n,raw):
    previous = m.adjusted.shift().iloc[:,1:n+1]
    amount = m.amount.shift().iloc[:,1:n+1]
    industry = pd.read_csv(ROOT/"v85/features.csv",dtype={"code":str}).set_index("code").industry
    labels = industry.loc[m.codes[1:n+1]].to_numpy()
    change = previous/previous.shift(5)-1
    peers = change.T.groupby(labels)
    median = peers.transform("median").T
    rank = peers.rank(pct=True).T.where(peers.transform("count").T>=3)
    heavy = (previous<previous.shift()) & (amount>1.5*amount.shift().rolling(20).median())
    declining = np.zeros_like(raw,dtype=bool)
    declining[2:] = (raw[2:]<raw[1:-1]) & (raw[1:-1]<raw[:-2])
    return declining,heavy.to_numpy(),median.to_numpy(),rank.to_numpy()


def replay(m,plan,gate,mark,filters,year,label,rule,case):
    folder = OUT/label/rule
    folder.mkdir(parents=True,exist_ok=True)
    held = -1
    first = -1
    log = []
    def decide(i,j,target):
        nonlocal held,first
        if held!=j:
            held = j
            first = i-1
        age = i-first
        if j<1 or age<2 or age>5 or not gate[first] or not gate[i] or target!=j:
            return target
        if min(m.bars[i,30,j,4],m.bars[i,30,0,4],m.bars[first,30,0,4])<=0:
            return target
        excess = mark[i,j]/mark[first,j]-mark[i,0]/mark[first,0]
        flags = {"trend":bool(filters[0][i,j]),"volume":bool(filters[1][i,j-1]),
                 "industry":bool(filters[2][i,j-1]<0 and filters[3][i,j-1]<filters[3][first,j-1])}
        votes = sum(flags.values())
        exit_now = excess<0 and (flags.get(rule,False) or (rule=="two" and votes>=2)
                                 or rule=="behind" or (rule=="day2" and age==2))
        log.append(dict(year=year,pool=label,rule=rule,scenario=case,date=m.days[i],
                        entry=m.days[first],code=m.codes[j],age=age,excess=excess,exit=exit_now,**flags))
        return -1 if exit_now else target
    row = core.replay(m,plan,year,100000,40,case,folder,execution="directional",on_target=decide)
    core.verify(m,next(pd.DataFrame([row]).itertuples()),folder,execution="directional")
    if rule in ("base","day2"):
        ref = ROOT/"v89"/label/("base" if rule=="base" else "exit2")
        for tail in (".csv","_nav.csv"):
            file = f"{year}_100000_40_{case}"+tail
            assert (folder/file).read_bytes()==(ref/file).read_bytes()
    row.update(pool=label,rule=rule,ret=row[year],last=m.days[-1],exits=sum(x["exit"] for x in log))
    return row,log


def study(year,base,group,label,cache,days,stop,fixed,gate):
    codes = list(dict.fromkeys(group+base))
    m = assemble(codes,cache,days,stop)
    pulse = core.Pulse(m)
    raw = pulse.strength((5,10,20))
    v = pulse.intraday(30)
    eligible = np.arange(len(m.codes))<=len(group)
    ok = v[3] & (v[2]>1.03) & (raw>1.1) & eligible
    keep = pulse.mask & (raw>.88) & gate[:,None] & eligible
    plan = core.rotate(np.where(ok,raw,-1),keep,gate,30,None)
    mapping = np.array([0]+[m.codes.index(c) for c in base]+[-1])
    plan[~gate,:-1] = mapping[fixed[~gate,-2,None]]
    filters = conditions(m,len(group),raw)
    mark = m.adjusted.shift().to_numpy()*v[0]
    for rule in ("base","day2","behind","trend","volume","industry","two"):
        for case in ("normal","adverse"):
            yield replay(m,plan,gate,mark,filters,year,label,rule,case)


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    rows = []
    reviews = []
    for args in windows(OUT):
        for result in study(*args):
            rows.append(result[0])
            reviews.extend(result[1])
        print(args[0],args[3],flush=True)
    pd.DataFrame(rows).to_csv(OUT/"results.csv",index=False)
    pd.DataFrame(reviews).to_csv(OUT/"reviews.csv",index=False)
