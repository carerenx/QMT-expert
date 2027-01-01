from pathlib import Path
import sys,json,math,statistics,hashlib
from collections import defaultdict
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_peer_timing_20270101"
base=(OUT/"peer_research.py").read_text(encoding="utf-8").split("for pool,folder,n in pools:")[0]
ns={};exec(compile(base,"peer_readers","exec"),ns)
days=ns["days"];a,b=ns["a"],ns["b"];periods=ns["periods"];cash=ns["cash"];ETF=ns["ETF"]
months=days.to_period("M");starts=np.flatnonzero(np.r_[True,months[1:]!=months[:-1]])
assetret=ETF["logdaily"];marketnow=np.log1p(ETF["change"])
etf_y=np.full(len(days),np.nan);etf_y[:-3]=ETF["sell_adj"][3:]/ETF["buy_adj"][:-3]-1
groups=("lead","corr","random")
def cor(x,y,m):
    if np.count_nonzero(m)<30:return None
    a=x[m];b=y[m];a=a-a.mean();b=b-b.mean();den=np.linalg.norm(a)*np.linalg.norm(b)
    if den<=1e-12:return None
    return float(a@b/den)
records=[];fits=[];rows=[]
for pool,folder,n in ns["pools"]:
    audit=pd.read_csv(folder/"audit.csv",dtype={"code":str});codes=sorted(c for c in audit.loc[audit.accepted,"code"] if c!="510300")
    assert len(codes)==n
    actions=ns["ns"]["acts"](folder);D={c:ns["ns"]["load"](c,folder,actions) for c in codes}
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    qual=mat("qual");dlog=mat("logdaily");ch=np.log1p(mat("change"));excess=ch-marketnow[:,None];tenvol=mat("tenvol")
    buy=mat("buy_adj");sell=mat("sell_adj");Y=np.full(qual.shape,np.nan);Y[:-3]=sell[3:]/buy[:-3]-1
    Yres=Y-etf_y[:,None]
    pred={g:np.full(qual.shape,np.nan) for g in groups};pass_signal={g:np.zeros(qual.shape,bool) for g in groups}
    for u,start in enumerate(starts):
        end=starts[u+1] if u+1<len(starts) else len(days)
        if start<120 or end<=a or start>b:continue
        past=dlog[start-60:start];r=assetret[start-60:start];x=r-r.mean()
        beta=x@(past-past.mean(axis=0))/(x@x);resid=past-r[:,None]*beta[None,:]
        with np.errstate(divide="ignore",invalid="ignore"):corr=np.corrcoef(resid,rowvar=False)
        lo=start-120;hi=start-3;mid=(lo+hi)//2
        assert hi-1+3<start
        month=str(months[start]);sl=slice(start,end)
        for k,c in enumerate(codes):
            related=sorted((j for j in range(n) if j!=k and np.isfinite(corr[k,j]) and corr[k,j]>=.30),key=lambda j:(-corr[k,j],codes[j]))[:10]
            if len(related)<2:continue
            lead_scores=[]
            for j in related:
                corrs=[]
                for s,e in ((lo,mid),(mid,hi)):
                    m=qual[s:e,k]&(tenvol[s:e,j]>0)&np.isfinite(Yres[s:e,k])
                    rho=cor(excess[s:e,j],Yres[s:e,k],m)
                    corrs.append(rho)
                if all(v is not None and v>=.10 for v in corrs):
                    lead_scores.append((min(corrs),j,corrs))
            lead_scores=sorted(lead_scores,key=lambda v:(-v[0],codes[v[1]]))[:3]
            if len(lead_scores)<2:continue
            leaders=[v[1] for v in lead_scores];nlead=len(leaders);cl=related[:nlead]
            rand=sorted(related,key=lambda j:hashlib.sha256(f"{month}/{c}/{codes[j]}".encode("ascii")).digest())[:nlead]
            ns2={"lead":leaders,"corr":cl,"random":rand}
            train_valid=qual[lo:hi,k]&np.isfinite(Y[lo:hi,k]);test_valid=qual[sl,k].copy()
            for g,ids in ns2.items():
                train_valid&=(tenvol[lo:hi][:,ids]>0).all(axis=1)
                test_valid&=(tenvol[sl][:,ids]>0).all(axis=1)
            if train_valid.sum()<60:continue
            ids=np.flatnonzero(train_valid)+lo;assert ids.max()+3<start
            y=Y[ids,k];ym=y.mean()
            records.append(dict(pool=pool,month=month,stock=c,leader=" ".join(codes[j] for j in leaders),
                                corr=" ".join(codes[j] for j in cl),random=" ".join(codes[j] for j in rand),
                                min_leading=float(min(v[0] for v in lead_scores)),last_training_exit=str(days[ids.max()+3].date()),month_start=str(days[start].date())))
            for g,ids2 in ns2.items():
                gmean=excess[ids][:,ids2].mean(axis=1);mu=gmean.mean();sd=gmean.std()
                if sd<=1e-12:continue
                z=(gmean-mu)/sd;coef=float(np.mean(z*(y-ym))/(np.mean(z*z)+.1))
                now=excess[sl][:,ids2].mean(axis=1);frac=(excess[sl][:,ids2]>0).mean(axis=1)
                pred[g][sl,k]=np.where(test_valid,float(ym)+(now-mu)/sd*coef,np.nan)
                pass_signal[g][sl,k]=test_valid&(now>.005)&(frac>=2/3)&(ch[sl,k]>0)&(pred[g][sl,k]>.006)
                fits.append(dict(pool=pool,month=month,stock=c,group=g,train_n=len(y),train_exit=str(days[ids.max()+3].date()),month_start=str(days[start].date()),intercept=float(ym),coef=coef,feature_mean=float(mu),sd=float(sd)))
    for scope in ("cash","standalone"):
        avail=cash if scope=="cash" else np.ones(len(days),bool)
        for period,(s,e) in periods.items():
            for g in groups:
                i=s
                while i<=e:
                    if not avail[i]:i+=1;continue
                    selected=np.flatnonzero(pass_signal[g][i])
                    if len(selected)<3:i+=1;continue
                    if i+3>e:break
                    j=i+3
                    if scope=="cash":
                        for q in range(i+1,j):
                            if not avail[q]:j=q;break
                    selected=sorted(selected,key=lambda z:(-pred[g][i,z],codes[z]))[:5]
                    names=[codes[z] for z in selected];nsel=len(names)
                    gr,cap,corp=ns["ns"]["group_value"](D,names,i,j,5)
                    allnames=[codes[k] for k in np.flatnonzero(qual[i])]
                    av,_,_=ns["ns"]["group_value"](D,allnames,i,j,len(allnames));av*=nsel/5
                    rows.append(dict(pool=pool,scope=scope,period=period,group=g,start=str(days[i].date()),end=str(days[j].date()),n=nsel,names=" ".join(names),
                      gross=gr,net06=gr-.006*nsel/5,pool_return=av,capacity=cap,corp=corp,forecast=statistics.mean(pred[g][i,x] for x in selected)))
                    i=j+1
    print(pool,"directional done",flush=True)
by=defaultdict(list)
for r in rows:by[r["pool"],r["scope"],r["period"],r["group"]].append(r)
summary=[]
for pool,_,_ in ns["pools"]:
    for scope in ("cash","standalone"):
        for period in periods:
            for g in groups:
                rr=by[pool,scope,period,g];s=dict(pool=pool,scope=scope,period=period,group=g,n=len(rr))
                if rr:
                    net=[r["net06"] for r in rr]
                    s.update(net06=statistics.mean(net),gross=statistics.mean(r["gross"] for r in rr),
                      trim3=statistics.mean(sorted(net)[:-3]) if len(net)>3 else None,delta=statistics.mean(r["gross"]-r["pool_return"] for r in rr),
                      capacity=sum(r["capacity"]==r["n"] for r in rr),prediction=statistics.mean(r["forecast"] for r in rr))
                summary.append(s)
lookup={(r["pool"],r["scope"],r["period"],r["group"]):r for r in summary}
gate={}
for scope in ("cash","standalone"):
    failures=[]
    for pool,_,_ in ns["pools"]:
        for period in ("early","late"):
            l=lookup[pool,scope,period,"lead"];c=lookup[pool,scope,period,"corr"];r=lookup[pool,scope,period,"random"]
            if l["n"]<10 or not c["n"] or not r["n"]:failures.append(pool+"/"+period+": insufficient")
            elif not(l["net06"]>0 and l["trim3"] is not None and l["trim3"]>0 and l["net06"]>max(c["net06"],r["net06"])):failures.append(pool+"/"+period+": gate failed")
    gate[scope]=dict(pass_gate=not failures,failures=failures)
pd.DataFrame(records).to_csv(OUT/"directional_links.csv",index=False)
pd.DataFrame(fits).to_csv(OUT/"directional_fits.csv",index=False)
pd.DataFrame(rows).to_csv(OUT/"directional_rounds.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"directional_summary.csv",index=False)
(OUT/"directional_result.json").write_text(json.dumps(dict(summary=summary,gate=gate,links=len(records),fits=len(fits),rounds=len(rows)),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("DIRECTIONAL",len(records),"links",len(fits),"fits",len(rows),"paths",gate,flush=True)
for r in summary:
    if r["period"]=="full":print(r)

