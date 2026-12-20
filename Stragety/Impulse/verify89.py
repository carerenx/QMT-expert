from pathlib import Path
import numpy as np
import pandas as pd
root = Path("output/impulse/v89")
def read(name):
    return pd.read_csv(root/(name+".csv"),dtype={"code":str})
r=read("results")
e=read("events")
p=read("positions")
t=read("triggers")
assert len(r)==168 and len(e)==576 and not r.duplicated(["year","rule","scenario","pool"]).any()
old=pd.read_csv(root.parent/"v88/events.csv",dtype={"code":str})
for key in ["ex1","ex5","ex10"]:
    assert np.allclose(e[key],old[key],equal_nan=True)
assert e.code.equals(old.code) and e.day.equals(old.day)
for x in r.itertuples():
    folder=root/x.pool/x.rule
    nav=pd.read_csv(folder/f"{x.year}_100000_40_{x.scenario}_nav.csv",index_col=0).nav
    assert np.isclose(nav.iloc[-1]/100000-1,x.ret)
    assert np.isclose((np.r_[100000,nav]/np.maximum.accumulate(np.r_[100000,nav])-1).min(),x.drawdown)
    if x.rule.startswith("exit"):
        book=pd.read_csv(folder/f"{x.year}_100000_40_{x.scenario}.csv",dtype={"code":str})
        triggers=t[(t.rule==x.rule)&(t.pool==x.pool)&(t.scenario==x.scenario)&(t.year==x.year)]
        assert len(triggers)==x.signals
        for z in triggers.itertuples():
            i=nav.index.get_loc(z.date)
            first=nav.index[i-int(x.rule[-1])]
            assert ((book.date==first)&(book.code==z.code)&(book.qty>0)).any()
            a=e[(e.day==first)&(e.code==z.code)]
            assert len(a)==1 and np.isclose(a.iloc[0]["ex"+x.rule[-1]],z.excess) and z.excess<0
summary=[]
for (label,case),g in r.groupby(["pool","scenario"]):
    w=g.pivot(index="year",columns="rule",values="ret")
    dd=g.pivot(index="year",columns="rule",values="drawdown")
    if case=="normal":
        print(label,w.round(4).to_string())
    for key in w.columns:
        delta=w[key]-w.base
        summary.append(dict(pool=label,case=case,rule=key,wins=(delta>1e-9).sum(),losses=(delta< -1e-9).sum(),
                            ties=(abs(delta)<=1e-9).sum(),mean=delta.mean(),median=delta.median(),
                            shallower=(dd[key]>dd.base+1e-9).sum(),deeper=(dd[key]<dd.base-1e-9).sum(),
                            triggers=g[g.rule==key].signals.sum()))
s=pd.DataFrame(summary)
s.to_csv(root/"summary.csv",index=False)
print(s[s.case=="normal"].round(4).to_string(index=False))
print(s[s.case=="adverse"][["pool","rule","wins","losses","ties"]].to_string(index=False))
a=p[p.strong]
print(a.groupby(["pool","closed"]).size())
print(a[a.closed].groupby(["pool",a.net>0]).days.agg(["count","mean","median"]))
stats=[]
for label,g in e.groupby("pool"):
    print(label,g.groupby(g.lift>0).ex5.agg(["count","mean","median"]))
    for h in [1,2,3,5]:
        col="ex"+str(h)
        for neg in [True,False]:
            z=a[(a.pool==label)&a.closed&a[col].notna()&((a[col]<0)==neg)]
            events=g[g.ex10.notna()&g[col].notna()&((g[col]<0)==neg)]
            stats.append(dict(pool=label,h=h,behind=neg,n=len(z),wins=(z.net>0).sum(),large=(z.net>.2).sum(),
                              mean=z.net.mean(),median=z.net.median(),signals=len(events),ex10=events.ex10.mean()))
pd.DataFrame(stats).to_csv(root/"outcomes.csv",index=False)
print(pd.DataFrame(stats).round(4).to_string(index=False))
forward=[]
for label,g in e.groupby("pool"):
    for h in [1,2,3,5]:
        col="ex"+str(h)
        target="forward"+str(h)
        sample=g.dropna(subset=[col,target]).copy()
        sample["behind"]=sample[col]<0
        daily=sample.groupby(["day","behind"])[target].mean().unstack().dropna()
        for neg,z in sample.groupby("behind"):
            forward.append(dict(pool=label,h=h,behind=neg,n=len(z),mean=z[target].mean(),median=z[target].median(),
                                paired_days=len(daily),matched=daily[neg].mean()))
pd.DataFrame(forward).to_csv(root/"forward.csv",index=False)
print(pd.DataFrame(forward).round(4).to_string(index=False))
lift=[]
for label,g in e.groupby("pool"):
    for h in [5,10,20]:
        for rising,z in g.groupby(g["rank"+str(h)]>g.rank1):
            lift.append(dict(pool=label,lag=h,rising=rising,n=len(z),valid=z.ex5.count(),mean=z.ex5.mean(),median=z.ex5.median()))
pd.DataFrame(lift).to_csv(root/"lift.csv",index=False)
print(pd.DataFrame(lift).round(4).to_string(index=False))
