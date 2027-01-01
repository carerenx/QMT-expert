from pathlib import Path
import sys,json,statistics,hashlib
from collections import defaultdict
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_peer_timing_20270101"
base=(OUT/"peer_research.py").read_text(encoding="utf-8").split("for pool,folder,n in pools:")[0]
ns={};exec(compile(base,"peer_readers","exec"),ns)
days=ns["days"];a,b=ns["a"],ns["b"];periods=ns["periods"];cash=ns["cash"];ETF=ns["ETF"]
months=days.to_period("M");starts=np.flatnonzero(np.r_[True,months[1:]!=months[:-1]])
assetret=ETF["logdaily"];market5=np.log1p(ETF["r5"]);market20=np.log1p(ETF["r20"]);marketnow=np.log1p(ETF["change"])
models=("own","peer","placebo")
rows=[];fits=[];calibration=[]
for pool,folder,n in ns["pools"]:
    audit=pd.read_csv(folder/"audit.csv",dtype={"code":str});codes=sorted(c for c in audit.loc[audit.accepted,"code"] if c!="510300")
    assert len(codes)==n
    acts=ns["ns"]["acts"](folder);D={c:ns["ns"]["load"](c,folder,acts) for c in codes}
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    qual=mat("qual");dlog=mat("logdaily");l5=np.log1p(mat("r5"));l20=np.log1p(mat("r20"));ch=np.log1p(mat("change"))
    ob=mat("openbounce");vol=mat("vol");tenvol=mat("tenvol")
    shape=qual.shape
    def broadcast(x):return np.broadcast_to(x[:,None],shape)
    Xown=np.stack([l5,l20,ch,ob,vol,broadcast(market5),broadcast(market20),broadcast(marketnow)],axis=2)
    xp={g:np.full((len(days),n,5),np.nan) for g in ("peer","placebo")}
    groups_n=np.zeros(shape,dtype=np.int8)
    for u,start in enumerate(starts):
        end=starts[u+1] if u+1<len(starts) else len(days)
        if start<60 or start>b:continue
        past=dlog[start-60:start];r=assetret[start-60:start];x=r-r.mean()
        beta=x@(past-past.mean(axis=0))/(x@x)
        residual=past-r[:,None]*beta[None,:]
        with np.errstate(divide="ignore",invalid="ignore"):corr=np.corrcoef(residual,rowvar=False)
        month=str(months[start]);sl=slice(start,end)
        for k,code in enumerate(codes):
            peer=sorted((j for j in range(n) if j!=k and np.isfinite(corr[k,j]) and corr[k,j]>=.30),key=lambda j:(-corr[k,j],codes[j]))[:5]
            if len(peer)<3:continue
            rand=sorted((j for j in range(n) if j!=k and np.isfinite(corr[k,j])),key=lambda j:hashlib.sha256(f"{month}/{code}/{codes[j]}".encode("ascii")).digest())[:len(peer)]
            assert len(rand)==len(peer)
            groups_n[sl,k]=len(peer)
            for g,neighbors in (("peer",peer),("placebo",rand)):
                p5=l5[sl][:,neighbors].mean(axis=1);p20=l20[sl][:,neighbors].mean(axis=1);pnow=ch[sl][:,neighbors].mean(axis=1);frac=(ch[sl][:,neighbors]>0).mean(axis=1)
                z=np.stack([p5-market5[sl],p20-market20[sl],pnow-marketnow[sl],frac,l5[sl,k]-p5],axis=1)
                complete=(tenvol[sl][:,neighbors]>0).all(axis=1)&np.isfinite(z).all(axis=1)
                xp[g][sl,k,:]=np.where(complete[:,None],z,np.nan)
    features={"own":Xown,"peer":np.concatenate((Xown,xp["peer"]),axis=2),"placebo":np.concatenate((Xown,xp["placebo"]),axis=2)}
    valid=qual&(groups_n>=3)&np.isfinite(features["peer"]).all(axis=2)&np.isfinite(features["placebo"]).all(axis=2)
    buy=mat("buy_adj");sell=mat("sell_adj")
    Y=np.full(shape,np.nan);Y[:-3]=sell[3:]/buy[:-3]-1
    prediction={g:np.full(shape,np.nan) for g in models}
    for u,start in enumerate(starts):
        end=starts[u+1] if u+1<len(starts) else len(days)
        if end<=a or start>b:continue
        lo=max(0,start-120);hi=start-3
        if hi<=lo:continue
        mask=valid[lo:hi]&np.isfinite(Y[lo:hi])
        dates,stocks=np.nonzero(mask);date_counts=np.bincount(dates,minlength=hi-lo)
        if np.count_nonzero(date_counts)<30:continue
        assert lo+dates.max()+3<start
        weights=1/date_counts[dates];weights=weights/weights.sum()
        y=Y[lo:hi][mask];ym=float(weights@y);yc=y-ym
        for g in models:
            train=features[g][lo:hi][mask]
            mean=weights@train;sd=np.sqrt(weights@((train-mean)**2));sd=np.where(sd>1e-12,sd,1)
            z=(train-mean)/sd
            # weighted MSE + fixed ridge shrinkage
            covariance=z.T@(z*weights[:,None]);rhs=z.T@(weights*yc)
            coef=np.linalg.solve(covariance+.10*np.eye(z.shape[1]),rhs)
            now=features[g][start:end];forecast=ym+((now-mean)/sd)@coef
            prediction[g][start:end]=np.where(valid[start:end],forecast,np.nan)
            fits.append(dict(pool=pool,model=g,month=str(months[start]),first_train=str(days[lo+dates.min()].date()),
                             last_train_entry=str(days[lo+dates.max()].date()),last_train_exit=str(days[lo+dates.max()+3].date()),month_start=str(days[start].date()),
                             n_samples=len(y),n_training_days=int(np.count_nonzero(date_counts)),intercept=ym,coef=" ".join(map(str,coef)),mean=" ".join(map(str,mean)),sd=" ".join(map(str,sd))))
    # Predictive error and daily cross-sectional rank correlation (descriptive: overlapping labels).
    for period,(s,e) in periods.items():
        for g in models:
            p=prediction[g][s:e-2];truth=Y[s:e-2];mask=np.isfinite(p)&np.isfinite(truth)
            ics=[]
            for j in range(len(p)):
                x=mask[j]
                if x.sum()>=10:
                    u=pd.Series(p[j,x]).rank().to_numpy();v=pd.Series(truth[j,x]).rank().to_numpy()
                    if np.std(u)>0 and np.std(v)>0:ics.append(float(np.corrcoef(u,v)[0,1]))
            calibration.append(dict(pool=pool,period=period,model=g,n=int(mask.sum()),rmse=float(np.sqrt(np.mean((p[mask]-truth[mask])**2))) if mask.any() else None,
              ic=statistics.mean(ics) if ics else None,ic_days=len(ics)))
    for scope in ("cash","standalone"):
        avail=cash if scope=="cash" else np.ones(len(days),bool)
        for period,(s,e) in periods.items():
            for g in models:
                i=s
                while i<=e:
                    if not avail[i]:i+=1;continue
                    selected=np.flatnonzero(prediction[g][i]>.006)
                    if len(selected)<3:i+=1;continue
                    if i+3>e:break
                    j=i+3
                    if scope=="cash":
                        for q in range(i+1,j):
                            if not avail[q]:j=q;break
                    selected=sorted(selected,key=lambda z:(-prediction[g][i,z],codes[z]))[:5]
                    names=[codes[x] for x in selected];nsel=len(names)
                    gr,cap,corp=ns["ns"]["group_value"](D,names,i,j,5)
                    allnames=[codes[k] for k in np.flatnonzero(qual[i])]
                    avg,_,_=ns["ns"]["group_value"](D,allnames,i,j,len(allnames));avg*=nsel/5
                    matched={}
                    if g=="peer":
                        for base in ("own","placebo"):
                            u=np.flatnonzero(prediction[base][i]>.006);m=min(len(u),nsel)
                            if m>=3:
                                base_names=[codes[x] for x in sorted(u,key=lambda z:(-prediction[base][i,z],codes[z]))[:m]]
                                val1=ns["ns"]["group_value"](D,names[:m],i,j,5)[0]
                                val2=ns["ns"]["group_value"](D,base_names,i,j,5)[0]
                                matched[base]=val1-val2
                    rows.append(dict(pool=pool,scope=scope,period=period,model=g,start=str(days[i].date()),end=str(days[j].date()),
                                     n=nsel,names=" ".join(names),forecast=statistics.mean(prediction[g][i,x] for x in selected),
                                     gross=gr,net03=gr-.003*nsel/5,net06=gr-.006*nsel/5,pool_return=avg,capacity=cap,corp=corp,
                                     matched_own=matched.get("own"),matched_placebo=matched.get("placebo")))
                    i=j+1
    print(pool,"done",flush=True)
groups=defaultdict(list)
for r in rows:groups[r["pool"],r["scope"],r["period"],r["model"]].append(r)
summary=[]
for pool,_,_ in ns["pools"]:
    for scope in ("cash","standalone"):
        for period in periods:
            for g in models:
                rr=groups[pool,scope,period,g];s=dict(pool=pool,scope=scope,period=period,model=g,n=len(rr))
                if rr:
                    ret=[r["net06"] for r in rr]
                    s.update(net06=statistics.mean(ret),net03=statistics.mean(r["net03"] for r in rr),gross=statistics.mean(r["gross"] for r in rr),
                             trim3=statistics.mean(sorted(ret)[:-3]) if len(ret)>3 else None,
                             delta=statistics.mean(r["gross"]-r["pool_return"] for r in rr),capacity=sum(r["n"]==r["capacity"] for r in rr),
                             forecast=statistics.mean(r["forecast"] for r in rr))
                    for name in ("own","placebo"):
                        v=[r["matched_"+name] for r in rr if r["matched_"+name] is not None]
                        s["matched_"+name]=statistics.mean(v) if v else None;s["matched_"+name+"_n"]=len(v)
                summary.append(s)
lookup={(r["pool"],r["scope"],r["period"],r["model"]):r for r in summary}
gate={}
for scope in ("cash","standalone"):
    failures=[]
    for pool,_,_ in ns["pools"]:
        for period in ("early","late"):
            p=lookup[pool,scope,period,"peer"];o=lookup[pool,scope,period,"own"];r=lookup[pool,scope,period,"placebo"]
            if p["n"]<10 or not o["n"] or not r["n"]:failures.append(pool+"/"+period+": insufficient")
            elif not(p["net06"]>0 and p["trim3"] is not None and p["trim3"]>0 and p["net06"]>max(o["net06"],r["net06"])):failures.append(pool+"/"+period+": gate failed")
    gate[scope]=dict(pass_gate=not failures,failures=failures)
pd.DataFrame(rows).to_csv(OUT/"rolling_rounds.csv",index=False)
pd.DataFrame(fits).to_csv(OUT/"rolling_model_fits.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"rolling_summary.csv",index=False)
pd.DataFrame(calibration).to_csv(OUT/"rolling_calibration.csv",index=False)
(OUT/"rolling_result.json").write_text(json.dumps(dict(summary=summary,calibration=calibration,gate=gate,n_fits=len(fits),rounds=len(rows)),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("ROLLING",len(fits),"fits",len(rows),"round paths",gate,flush=True)
for r in summary:
    if r["period"]=="full" and r["scope"]=="cash":print(r)
for r in calibration:
    if r["period"]=="full":print(r)

