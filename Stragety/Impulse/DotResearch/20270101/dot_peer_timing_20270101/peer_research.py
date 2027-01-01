from pathlib import Path
import sys,json,math,statistics,hashlib
from collections import defaultdict
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_peer_timing_20270101"
# Reuse the independently written, read-only audited-data reader, not its prior execution.
src=(ROOT/"dot_regime_redesign_20270101/screen.py").read_text(encoding="utf-8").split("allrows=[];counts=[];ss=[]")[0]
src=src.replace('return dict(qual=qualification,scoreold=', 'return dict(logdaily=np.log(ratios),prevadj=np.r_[adj[0],adj[:-1]],ma20=roll(adj,20),highclose=roll(adj,20,"max"),tenvol=v[:,30].copy(),qual=qualification,scoreold=')
ns={};exec(compile(src,"audited_reader","exec"),ns)
days=ns["days"];a,b=ns["a"],ns["b"];periods=ns["periods"];cash=ns["elig"];ETF=ns["ETF"]
assetret=ETF["logdaily"]
H={"catchup":3,"breakout":5,"rebound":3}
months=days.to_period("M");starts=np.flatnonzero(np.r_[True,months[1:]!=months[:-1]])
pools=[("original",ROOT/"v64/data",105),("E",ROOT/"v73/E/data",134),("F",ROOT/"v73/F/data",123),
       ("C",ROOT/"v73/C/data",127),("D",ROOT/"v73/D/data",123)]
used=set();records={};univ={};signal_by_pool={};self_by_pool={};score_by_pool={};breadth={};links=[];results=[];freq=[]
for pool,folder,n in pools:
    audit=pd.read_csv(folder/"audit.csv",dtype={"code":str})
    codes=sorted(x for x in audit.loc[audit.accepted,"code"] if x!="510300")
    assert len(codes)==n and not used.intersection(codes)
    used.update(codes);actions=ns["acts"](folder)
    D={c:ns["load"](c,folder,actions) for c in codes};records[pool]=D;univ[pool]=codes
    def mat(k):return np.stack([D[c][k] for c in codes],axis=1)
    qual=mat("qual");dlog=mat("logdaily");l5=np.log1p(mat("r5"));l20=np.log1p(mat("r20"))
    ch=np.log1p(mat("change"));ob=mat("openbounce");ten=mat("ten_adj");ph=mat("highclose");tenvol=mat("tenvol")
    selfm={"catchup":qual&(l5<=0)&(ch>0),"breakout":qual&(l5>0)&(ch>0)&(ten>ph),
           "rebound":qual&(l5<-.03)&(ch>0)&(ob>0)}
    self_by_pool[pool]=selfm
    # Using the same positive-volume rows to calculate before/after breadth.
    finite=(tenvol>0)&np.isfinite(mat("ma20"))
    denom=finite.sum(axis=1);previous=(finite&(mat("prevadj")>mat("ma20"))).sum(axis=1)/np.maximum(denom,1)
    current=(finite&(ten>mat("ma20"))).sum(axis=1)/np.maximum(denom,1)
    positive=(finite&(ch>0)).sum(axis=1)/np.maximum(denom,1)
    breadth[pool]=dict(denom=denom,previous=previous,current=current,positive=positive,n=n)
    signals={g:{k:np.zeros(qual.shape,bool) for k in H} for g in ("correlated","placebo")}
    scores={g:{k:np.full(qual.shape,np.nan) for k in H} for g in ("correlated","placebo")}
    for u,start in enumerate(starts):
        end=starts[u+1] if u+1<len(starts) else len(days)
        if start<60 or end<=a or start>b:continue
        past=dlog[start-60:start]
        market=assetret[start-60:start];x=market-market.mean()
        var=x@x;assert var>0
        beta=x@(past-past.mean(axis=0))/var
        resid=past-market[:,None]*beta[None,:]
        with np.errstate(divide="ignore",invalid="ignore"):corr=np.corrcoef(resid,rowvar=False)
        month=str(months[start])
        for c,code in enumerate(codes):
            candidates=sorted((k for k in range(n) if k!=c and np.isfinite(corr[c,k]) and corr[c,k]>=.30),key=lambda k:(-corr[c,k],codes[k]))[:5]
            if len(candidates)<3:continue
            placebo=sorted((k for k in range(n) if k!=c and np.isfinite(corr[c,k])),key=lambda k:hashlib.sha256(f"{month}/{code}/{codes[k]}".encode("ascii")).digest())[:len(candidates)]
            assert len(placebo)==len(candidates) and c not in placebo and c not in candidates
            links.append(dict(pool=pool,month=month,code=code,n=len(candidates),peers=" ".join(codes[k] for k in candidates),random=" ".join(codes[k] for k in placebo),
                              corr=float(np.mean([corr[c,k] for k in candidates])),placebo_corr=float(np.mean([corr[c,k] for k in placebo]))))
            sl=slice(start,end)
            for g,peers in (("correlated",candidates),("placebo",placebo)):
                spreadvol=np.std(past[:,c]-past[:,peers].mean(axis=1),ddof=1)
                if spreadvol<=0 or not np.isfinite(spreadvol):continue
                p5=l5[sl][:,peers].mean(axis=1);p20=l20[sl][:,peers].mean(axis=1)
                pnow=ch[sl][:,peers].mean(axis=1);pfrac=(ch[sl][:,peers]>0).mean(axis=1)
                pg=(tenvol[sl][:,peers]>0).all(axis=1)&np.isfinite(p5)&np.isfinite(p20)&np.isfinite(pnow)
                gap=l5[sl,c]-p5;currgap=ch[sl,c]-pnow
                conditions={
                  "catchup":pg&(p5>.02)&(gap<=-.02)&(pfrac>=.60)&(pnow>0)&(currgap>=0),
                  "breakout":pg&(p20>0)&(p5>.015)&(pfrac>=.80),
                  "rebound":pg&(p5<-.03)&(pnow>0)&(pfrac>=.80)&(gap<0)}
                ranking={"catchup":-gap/spreadvol,"breakout":currgap/spreadvol,"rebound":-gap/spreadvol}
                for k in H:
                    signals[g][k][sl,c]=conditions[k]&selfm[k][sl,c]
                    scores[g][k][sl,c]=ranking[k]
    signal_by_pool[pool]=signals;score_by_pool[pool]=scores
    print(pool,len(codes),"peer links",sum(1 for l in links if l["pool"]==pool),flush=True)
    def group(names,i,j,denom):
        return ns["group_value"](D,names,i,j,denom)
    for scope in ("cash","standalone"):
        avail=cash if scope=="cash" else np.ones(len(days),dtype=bool)
        for period,(start,end) in periods.items():
            for g in ("correlated","placebo"):
                for k,length in H.items():
                    x=signals[g][k];score=scores[g][k]
                    freq.append(dict(pool=pool,scope=scope,period=period,group=g,formula=k,days=int(avail[start:end+1].sum()),
                          self_ge3=int(((selfm[k][start:end+1].sum(axis=1)>=3)&avail[start:end+1]).sum()),
                          peer_ge3=int(((x[start:end+1].sum(axis=1)>=3)&avail[start:end+1]).sum())))
                    i=start
                    while i<=end:
                        if not avail[i]:i+=1;continue
                        inds=np.flatnonzero(x[i])
                        if len(inds)<3:i+=1;continue
                        if i+length>end:break
                        j=i+length
                        if scope=="cash":
                            for t in range(i+1,j):
                                if not avail[t]:j=t;break
                        sel=sorted(inds,key=lambda z:(-score[i,z],codes[z]))[:5]
                        assert all(np.isfinite(score[i,z]) for z in sel)
                        names=[codes[z] for z in sel];nsel=len(names)
                        ownnames=[codes[z] for z in np.flatnonzero(selfm[k][i])]
                        every=[codes[z] for z in np.flatnonzero(qual[i])]
                        gross,cap,corp=group(names,i,j,5)
                        own,_,_=group(ownnames,i,j,len(ownnames));own*=nsel/5
                        av,_,_=group(every,i,j,len(every));av*=nsel/5
                        etf=float((ETF["sell_adj"][j]/ETF["buy_adj"][i]-1)*nsel/5)
                        # Same-day equal-seat comparison of real and random neighborhoods when both available.
                        other="placebo" if g=="correlated" else "correlated"
                        oj=np.flatnonzero(signals[other][k][i]);matched=None;matched_n=min(nsel,len(oj))
                        if g=="correlated" and matched_n>=3:
                            mtrue=[codes[z] for z in sel[:matched_n]]
                            mfalse=[codes[z] for z in sorted(oj,key=lambda z:(-scores[other][k][i,z],codes[z]))[:matched_n]]
                            matched=group(mtrue,i,j,5)[0]-group(mfalse,i,j,5)[0]
                        results.append(dict(pool=pool,scope=scope,period=period,group=g,formula=k,start=str(days[i].date()),end=str(days[j].date()),
                          length=j-i,n=nsel,names=" ".join(names),gross=gross,net03=gross-.003*nsel/5,net06=gross-.006*nsel/5,
                          own=own,pool_return=av,etf=etf,capacity=cap,corp=corp,matched_delta=matched,matched_n=matched_n if matched is not None else 0))
                        i=j+1
    print("done",pool,flush=True)
# Breadth timing generated solely by E/F; C/D and original pools not used in signal generation.
def broad(p,key):
    v=breadth[p];good=v["denom"]>=math.ceil(.8*v["n"])
    if key=="turn":return good&(v["previous"]<.35)&(v["current"]>=.45)&(v["current"]-v["previous"]>=.10)
    return good&(v["previous"]>.55)&(v["current"]>=.60)&(v["current"]>=v["previous"])&(v["positive"]>=.60)
br=[];bfreq=[];signals_b={}
for f,length in (("turn",3),("continue",5)):
    signal=broad("E",f)&broad("F",f);signals_b[f]=signal
    for scope in ("cash","standalone"):
        avail=cash if scope=="cash" else np.ones(len(days),bool)
        for period,(start,end) in periods.items():
            bfreq.append(dict(formula=f,scope=scope,period=period,days=int(avail[start:end+1].sum()),signal_days=int((signal[start:end+1]&avail[start:end+1]).sum())))
            i=start
            while i<=end:
                if not (signal[i] and avail[i]):i+=1;continue
                if i+length>end:break
                j=i+length
                if scope=="cash":
                    for t in range(i+1,j):
                        if not avail[t]:j=t;break
                row=dict(formula=f,scope=scope,period=period,start=str(days[i].date()),end=str(days[j].date()),
                         etf=float(ETF["sell_adj"][j]/ETF["buy_adj"][i]-1),length=j-i)
                for p in ("original","C","D"):
                    D=records[p];names=[c for c in univ[p] if D[c]["qual"][i]]
                    avg,_,_=ns["group_value"](D,names,i,j,len(names))
                    row[p]=avg
                br.append(row);i=j+1
def trim(x):
    return statistics.mean(sorted(x)[:-3]) if len(x)>3 else None
summary=[];groups=defaultdict(list)
for r in results:groups[tuple(r[k] for k in ("pool","scope","period","group","formula"))].append(r)
for pool,_,_ in pools:
    for scope in ("cash","standalone"):
        for period in periods:
            for g in ("correlated","placebo"):
                for f in H:
                    rr=groups[pool,scope,period,g,f]
                    row=dict(pool=pool,scope=scope,period=period,group=g,formula=f,n=len(rr))
                    if rr:
                        avg=lambda k:statistics.mean(r[k] for r in rr)
                        d=[r["gross"]-r["own"] for r in rr];paired=[r["matched_delta"] for r in rr if r["matched_delta"] is not None]
                        row.update(gross=avg("gross"),net06=avg("net06"),delta_own=statistics.mean(d),trim3=trim(d),pool_return=avg("pool_return"),etf=avg("etf"),
                                   capacity=sum(r["capacity"]==r["n"] for r in rr),matched_n=len(paired),matched_mean=statistics.mean(paired) if paired else None,
                                   avg_seats=avg("n"))
                    summary.append(row)
lookup={tuple(r[k] for k in ("pool","scope","period","group","formula")):r for r in summary}
gate={}
for scope in ("cash","standalone"):
    for f in H:
        failures=[]
        for pool,_,_ in pools:
            for period in ("early","late"):
                real=lookup[pool,scope,period,"correlated",f];pla=lookup[pool,scope,period,"placebo",f]
                if real["n"]<10 or pla["n"]==0:failures.append(pool+"/"+period+": fewer than 10/zero placebo")
                elif not(real["net06"]>0 and real["trim3"] is not None and real["trim3"]>0 and real["net06"]>pla["net06"]):failures.append(pool+"/"+period+": gate failed")
        gate[scope+"/"+f]=dict(passed=not failures,failures=failures)
bs=[]
for f in ("turn","continue"):
    for scope in ("cash","standalone"):
        for period in periods:
            rr=[r for r in br if (r["formula"],r["scope"],r["period"])==(f,scope,period)]
            x=dict(formula=f,scope=scope,period=period,n=len(rr))
            if rr:
                r=[z["etf"] for z in rr];x.update(etf=statistics.mean(r),etf03=statistics.mean(r)-.003,etf_trim03=trim(r)-.003 if len(r)>3 else None)
                for p in ("original","C","D"):x[p+"06"]=statistics.mean(z[p] for z in rr)-.006
            bs.append(x)
bgate={}
for f in ("turn","continue"):
    for scope in ("cash","standalone"):
        req=[r for r in bs if r["formula"]==f and r["scope"]==scope and r["period"]!="full"]
        passed=all(r["n"]>=10 and r["etf03"]>0 and r["etf_trim03"]>0 for r in req) and sum(all(r[p+"06"]>0 for r in req) for p in ("original","C","D"))>=2
        bgate[scope+"/"+f]=passed
pd.DataFrame(links).to_csv(OUT/"monthly_neighbors.csv",index=False)
pd.DataFrame(freq).to_csv(OUT/"signal_frequency.csv",index=False)
pd.DataFrame(results).to_csv(OUT/"peer_rounds.csv",index=False)
pd.DataFrame(summary).to_csv(OUT/"peer_summary.csv",index=False)
pd.DataFrame(br).to_csv(OUT/"breadth_rounds.csv",index=False)
pd.DataFrame(bfreq).to_csv(OUT/"breadth_frequency.csv",index=False)
pd.DataFrame(bs).to_csv(OUT/"breadth_summary.csv",index=False)
pd.DataFrame(dict(day=days,turn=signals_b["turn"],continuation=signals_b["continue"],cash=cash,
                  E_prev=breadth["E"]["previous"],E_current=breadth["E"]["current"],F_prev=breadth["F"]["previous"],F_current=breadth["F"]["current"],E_positive=breadth["E"]["positive"],F_positive=breadth["F"]["positive"])).to_csv(OUT/"breadth_daily.csv",index=False)
(OUT/"result.json").write_text(json.dumps(dict(links=len(links),stocks=len(used),paths=len(results),summary=summary,gate=gate,breadth=bs,breadth_gate=bgate,breadth_paths=len(br),
         mean_corr=statistics.mean(l["corr"] for l in links),mean_placebo_corr=statistics.mean(l["placebo_corr"] for l in links)),indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else str(x)),encoding="utf-8")
print("PEER",len(used),len(links),len(results),"mean_corr",statistics.mean(l["corr"] for l in links),statistics.mean(l["placebo_corr"] for l in links),flush=True)
for r in summary:
    if r["period"]=="full" and r["scope"]=="cash" and r["group"]=="correlated":
        print(r,flush=True)
print("GATES",json.dumps(gate),"BREADTH",json.dumps(bgate),flush=True)
for r in bs:print(r,flush=True)

