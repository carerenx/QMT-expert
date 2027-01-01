from pathlib import Path
import sys,json,statistics
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_regime_20270101"
# Import only the data-reader definitions written for this study, without executing their main block.
source=(OUT/"cross_section.py").read_text(encoding="utf-8")
prefix=source.split('for j,c in enumerate(codes+["510300"]):')[0]
prefix=prefix.replace('    ratios=pd.Series(close/ref,index=days);adj=ratios.cumprod().to_numpy()',
'''    # Mirror the original historical_core prewarm special events for E/F, if present.
    special={"000728":("2020-10-22",9.36),"600179":("2020-12-07",5.09)}
    if code in special:
        day,r=special[code]
        ref[days.get_loc(pd.Timestamp(day))]=r
    ratios=pd.Series(close/ref,index=days);adj=ratios.cumprod().to_numpy()''')
ns={}
exec(compile(prefix,"cross_section_reader","exec"),ns)
days=ns["days"]
prior=json.loads((OUT/"cross_section.json").read_text(encoding="utf-8"))
rounds=[r for r in prior["rows"] if r["state"]=="dispersion"]
assert len([r for r in rounds if r["period"]=="full"])==66
results=[]
for pool,n in (("E",134),("F",123)):
    folder=ROOT/"v73"/pool/"data"
    audit=pd.read_csv(folder/"audit.csv",dtype={"code":str})
    codes=sorted(c for c in audit.loc[audit["accepted"],"code"] if c!="510300")
    assert len(codes)==n
    assert not (set(codes)&set(ns["codes"]))
    if pool=="E":e_codes=set(codes)
    else:assert not (set(codes)&e_codes)
    acts=pd.read_csv(folder/"actions.csv",dtype={"code":str});acts.date=pd.to_datetime(acts.date)
    ns["D"]=folder;ns["actions"]=acts
    records={}
    for k,c in enumerate(codes):
        records[c]=ns["load_stock"](c)
        if (k+1)%50==0:print(pool,k+1,flush=True)
    def value(c,i,j):
        v=records[c]
        q=int(10000/v["buy_raw"][i])//100*100
        return float(v["sell_adj"][j]/v["buy_adj"][i]-1),bool(q>=100 and v["buy_cap"][i]>=q and v["sell_cap"][j]>=q),bool(v["corporate"][j]>v["corporate"][i])
    for r in rounds:
        i=days.get_loc(pd.Timestamp(r["start"]));j=days.get_loc(pd.Timestamp(r["end"]))
        names=sorted([c for c in codes if records[c]["eligible"][i]],key=lambda c:(-records[c]["score"][i],c))
        if len(names)<10:
            results.append(dict(pool=pool,period=r["period"],start=r["start"],end=r["end"],n=len(names),complete=False))
            continue
        vals=[value(c,i,j) for c in names]
        top=float(np.mean([v[0] for v in vals[:5]]));nxt=float(np.mean([v[0] for v in vals[5:10]]))
        av=float(np.mean([v[0] for v in vals]))
        results.append(dict(pool=pool,period=r["period"],start=r["start"],end=r["end"],n=len(names),complete=True,
            top=top,next=nxt,pool_return=av,etf=r["etf"],names_next=" ".join(names[5:10]),
            next_feasible=sum(x[1] for x in vals[5:10]),next_corp=sum(x[2] for x in vals[5:10])))
summary=[]
for pool in ("E","F"):
    for period in ("full","early","late"):
        allrows=[r for r in results if r["pool"]==pool and r["period"]==period]
        rr=[r for r in allrows if r["complete"]]
        for control in ("top","pool_return","etf"):
            delta=[r["next"]-r[control] for r in rr];returns=[r["next"] for r in rr]
            summary.append(dict(pool=pool,period=period,control=control,n=len(rr),missing=len(allrows)-len(rr),
                            mean_next=statistics.mean(returns),comparator_mean=statistics.mean(r[control] for r in rr),delta=statistics.mean(delta),
                            median=statistics.median(delta),trim3=statistics.mean(sorted(delta)[:-3]),
                            after_06=statistics.mean(returns)-.006,capacity=sum(r["next_feasible"]==5 for r in rr),
                            corp=sum(r["next_corp"]>0 for r in rr)))
pd.DataFrame(results).to_csv(OUT/"dispersion_transfer_rounds.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"dispersion_transfer_summary.csv",index=False)
(OUT/"dispersion_transfer.json").write_text(json.dumps(dict(results=results,summary=summary),indent=2,allow_nan=False,default=lambda v:v.item() if isinstance(v,np.generic) else str(v)),encoding="utf-8")
print("TRANSFER",len(results),"paths")
for x in summary: print(x)

